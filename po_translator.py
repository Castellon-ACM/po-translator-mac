import os
import threading
from concurrent.futures import ThreadPoolExecutor

import polib
from deep_translator import GoogleTranslator
from PyObjCTools import AppHelper

from AppKit import (
    NSApplication, NSApp, NSWindow, NSView, NSTextField, NSButton,
    NSPopUpButton, NSProgressIndicator, NSColor, NSFont, NSOpenPanel,
    NSSavePanel, NSAlert, NSBackingStoreBuffered,
    NSWindowStyleMaskTitled, NSWindowStyleMaskClosable,
    NSWindowStyleMaskMiniaturizable, NSBezelStyleRounded,
    NSProgressIndicatorStyleBar, NSApplicationActivationPolicyRegular,
)
from Foundation import NSMakeRect

LANGUAGES = [
    ("Español", "es"),
    ("Inglés", "en"),
    ("Francés", "fr"),
    ("Alemán", "de"),
    ("Italiano", "it"),
    ("Portugués", "pt"),
    ("Catalán", "ca"),
    ("Neerlandés", "nl"),
    ("Chino (simplificado)", "zh-CN"),
    ("Japonés", "ja"),
]

WINDOW_WIDTH, WINDOW_HEIGHT = 420, 320
MAX_WORKERS = 8


class FlippedView(NSView):
    def isFlipped(self):
        return True


class TranslatorApp:
    def __init__(self):
        self.po_path = None
        self.window = self._build_window()
        self.window.makeKeyAndOrderFront_(None)
        NSApp.activateIgnoringOtherApps_(True)

    # ---------- UI ----------

    def _build_window(self):
        window = NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(
            NSMakeRect(200, 200, WINDOW_WIDTH, WINDOW_HEIGHT),
            NSWindowStyleMaskTitled | NSWindowStyleMaskClosable | NSWindowStyleMaskMiniaturizable,
            NSBackingStoreBuffered,
            False,
        )
        window.setTitle_("Traductor de archivos .po")
        window.setReleasedWhenClosed_(False)

        content = FlippedView.alloc().initWithFrame_(NSMakeRect(0, 0, WINDOW_WIDTH, WINDOW_HEIGHT))
        window.setContentView_(content)

        title = self._label("Traductor de .po", NSMakeRect(0, 20, WINDOW_WIDTH, 24), bold=True, size=17, center=True)
        content.addSubview_(title)

        choose_button = NSButton.alloc().initWithFrame_(NSMakeRect(30, 70, WINDOW_WIDTH - 60, 32))
        choose_button.setTitle_("Elegir archivo .po…")
        choose_button.setBezelStyle_(NSBezelStyleRounded)
        choose_button.setTarget_(self)
        choose_button.setAction_("chooseFile:")
        content.addSubview_(choose_button)

        self.file_label = self._label(
            "Ningún archivo seleccionado", NSMakeRect(30, 108, WINDOW_WIDTH - 60, 18),
            size=11, center=True, muted=True)
        content.addSubview_(self.file_label)

        lang_label = self._label("Traducir al idioma:", NSMakeRect(30, 145, 200, 18))
        content.addSubview_(lang_label)

        self.lang_popup = NSPopUpButton.alloc().initWithFrame_(
            NSMakeRect(30, 165, WINDOW_WIDTH - 60, 26))
        for name, code in LANGUAGES:
            self.lang_popup.addItemWithTitle_(f"{name} ({code})")
        content.addSubview_(self.lang_popup)

        self.translate_button = NSButton.alloc().initWithFrame_(NSMakeRect(30, 210, WINDOW_WIDTH - 60, 32))
        self.translate_button.setTitle_("Traducir")
        self.translate_button.setBezelStyle_(NSBezelStyleRounded)
        self.translate_button.setTarget_(self)
        self.translate_button.setAction_("translate:")
        self.translate_button.setEnabled_(False)
        content.addSubview_(self.translate_button)

        self.progress = NSProgressIndicator.alloc().initWithFrame_(NSMakeRect(30, 250, WINDOW_WIDTH - 60, 16))
        self.progress.setStyle_(NSProgressIndicatorStyleBar)
        self.progress.setIndeterminate_(False)
        self.progress.setMinValue_(0)
        self.progress.setMaxValue_(1)
        content.addSubview_(self.progress)

        self.status_label = self._label(
            "", NSMakeRect(0, 272, WINDOW_WIDTH, 18), size=11, center=True, muted=True)
        content.addSubview_(self.status_label)

        return window

    def _label(self, text, frame, bold=False, size=13, center=False, muted=False):
        field = NSTextField.alloc().initWithFrame_(frame)
        field.setStringValue_(text)
        field.setBezeled_(False)
        field.setDrawsBackground_(False)
        field.setEditable_(False)
        field.setSelectable_(False)
        font = NSFont.boldSystemFontOfSize_(size) if bold else NSFont.systemFontOfSize_(size)
        field.setFont_(font)
        if muted:
            field.setTextColor_(NSColor.secondaryLabelColor())
        if center:
            field.setAlignment_(1)  # NSTextAlignmentCenter
        return field

    # ---------- actions ----------

    def chooseFile_(self, sender):
        panel = NSOpenPanel.openPanel()
        panel.setAllowedFileTypes_(["po"])
        panel.setAllowsMultipleSelection_(False)
        panel.setCanChooseDirectories_(False)
        panel.setTitle_("Elige un archivo .po")
        if panel.runModal() == 1:
            self.po_path = panel.URLs()[0].path()
            self.file_label.setStringValue_(os.path.basename(self.po_path))
            self.translate_button.setEnabled_(True)

    def translate_(self, sender):
        if not self.po_path:
            return
        index = self.lang_popup.indexOfSelectedItem()
        lang_name, lang_code = LANGUAGES[index]

        self.translate_button.setEnabled_(False)
        self.status_label.setStringValue_("Cargando archivo…")
        self.progress.setDoubleValue_(0)

        threading.Thread(
            target=self._translate_in_background, args=(self.po_path, lang_code, lang_name),
            daemon=True,
        ).start()

    # ---------- background work ----------

    def _translate_in_background(self, po_path, lang_code, lang_name):
        try:
            pofile = polib.pofile(po_path)
            entries = [e for e in pofile if e.msgid and not e.obsolete]
            if not entries:
                self._on_main(self._finish, None, "El archivo no tiene textos para traducir.")
                return

            # Collect every distinct source string (singular + plural forms),
            # so repeated strings in the .po only get translated once. Keyed
            # by a whitespace-normalized form so near-identical variants
            # (stray leading/trailing spaces) still share one translation.
            def normalize(text):
                return " ".join(text.split())

            canonical_by_key = {}
            for entry in entries:
                for text in (entry.msgid, entry.msgid_plural):
                    if text:
                        canonical_by_key.setdefault(normalize(text), text)
            unique_sources = list(canonical_by_key.values())

            translations = {}
            total = len(unique_sources)
            done_count = [0]
            lock = threading.Lock()
            thread_local = threading.local()

            def get_translator():
                # GoogleTranslator mutates shared state on self before each
                # request, so concurrent threads must not share one instance.
                if not hasattr(thread_local, "translator"):
                    thread_local.translator = GoogleTranslator(source="auto", target=lang_code)
                return thread_local.translator

            def translate_one(text):
                result = self._safe_translate(get_translator(), text)
                with lock:
                    done_count[0] += 1
                    progress_value = done_count[0] / total
                    self._on_main(
                        self._update_progress, progress_value,
                        f"Traduciendo… {done_count[0]}/{total}")
                return text, result

            with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
                for text, result in executor.map(translate_one, unique_sources):
                    translations[normalize(text)] = result

            for entry in entries:
                if entry.msgid_plural:
                    entry.msgstr_plural = {
                        0: translations.get(normalize(entry.msgid)) or entry.msgid,
                        1: translations.get(normalize(entry.msgid_plural)) or entry.msgid_plural,
                    }
                else:
                    entry.msgstr = translations.get(normalize(entry.msgid)) or entry.msgid

            pofile.metadata["Language"] = lang_code

            base, ext = os.path.splitext(po_path)
            out_path = f"{base}.{lang_code}{ext}"
            pofile.save(out_path)

            self._on_main(self._finish, out_path, None)
        except Exception as exc:
            self._on_main(self._finish, None, f"Error al traducir: {exc}")

    def _safe_translate(self, translator, text):
        try:
            return translator.translate(text)
        except Exception:
            return text

    def _on_main(self, func, *args):
        AppHelper.callAfter(func, *args)

    def _update_progress(self, value, message):
        self.progress.setDoubleValue_(value)
        self.status_label.setStringValue_(message)

    def _finish(self, out_path, error_message):
        self.translate_button.setEnabled_(True)
        if error_message:
            self.status_label.setStringValue_("")
            alert = NSAlert.alloc().init()
            alert.setMessageText_("No se pudo traducir")
            alert.setInformativeText_(error_message)
            alert.runModal()
            return

        self.progress.setDoubleValue_(1)
        self.status_label.setStringValue_(f"Guardado en {os.path.basename(out_path)}")

        from AppKit import NSWorkspace
        NSWorkspace.sharedWorkspace().selectFile_inFileViewerRootedAtPath_(out_path, "")


def main():
    app = NSApplication.sharedApplication()
    app.setActivationPolicy_(NSApplicationActivationPolicyRegular)
    controller = TranslatorApp()
    app.run()


if __name__ == "__main__":
    main()
