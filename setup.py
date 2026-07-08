from setuptools import setup

APP = ['po_translator.py']
OPTIONS = {
    'argv_emulation': False,
    'includes': ['polib', 'deep_translator', 'PyObjCTools.AppHelper'],
    'plist': {
        'CFBundleName': 'Traductor PO',
        'CFBundleDisplayName': 'Traductor PO',
        'CFBundleIdentifier': 'com.masaifood.potranslator',
        'CFBundleShortVersionString': '1.0.0',
        'NSHighResolutionCapable': True,
    },
}

setup(
    app=APP,
    options={'py2app': OPTIONS},
    setup_requires=['py2app'],
)
