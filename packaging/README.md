PyInstaller packaging

Windows one-file example:

```powershell
pyinstaller --noconfirm --clean --onefile --windowed --name BatchRemuxTool src\app.py
```

See `spec` examples and adjust hiddenimports for PySide6 if necessary.
