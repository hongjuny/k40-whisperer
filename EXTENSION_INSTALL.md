# K40 Whisperer Inkscape Extension - Installation Guide

## Quick Start

### 1. Install Extension Files

The extension files are in `extensions/` directory:
- `k40_whisperer.inx` - Extension metadata
- `k40_extension.py` - Extension executable

**Copy these files to your Inkscape extensions directory:**

**macOS:**
```bash
cp extensions/* ~/Library/Application\ Support/org.inkscape.Inkscape/config/inkscape/extensions/
```

**Linux:**
```bash
cp extensions/* ~/.config/inkscape/extensions/
```

**Windows:**
```bash
copy extensions\* %APPDATA%\inkscape\extensions\
```

### 2. Restart Inkscape

After copying the files, restart Inkscape completely (quit and reopen).

### 3. Using the Extension

1. Open or create a design in Inkscape
2. Select the objects you want to laser cut/engrave
3. Go to: **Extensions → Laser → K40 Whisperer**
4. The extension will:
   - Render your selection at 1000 DPI
   - Launch K40 Whisperer with the image loaded
5. In K40 Whisperer:
   - Choose "Raster Engrave" or "Vector Cut"
   - Adjust settings (speed, power, etc.)
   - Send to laser!

## Workflow

```
Design in Inkscape
    ↓ (select objects)
Extensions → Laser → K40 Whisperer
    ↓ (renders 1000 DPI PNG)
K40 Whisperer launches with image
    ↓ (select operation)
Laser cuts/engraves!
```

## Troubleshooting

### Extension doesn't appear in menu
- Check files are in correct extensions directory
- Make sure `k40_extension.py` is executable: `chmod +x k40_extension.py`
- Restart Inkscape completely

### "No objects selected" error
- Select at least one object before calling the extension
- Use Edit → Select All (Ctrl+A) to select everything

### K40 Whisperer doesn't launch
- Check that `k40_whisperer.py` is in the parent directory of `extensions/`
- Verify Python 3 is installed: `python3 --version`

### Image doesn't load in K40 Whisperer
- Check terminal/console for error messages
- Make sure k40_whisperer.py was patched with `--load-image` support

## Requirements

- Inkscape (any recent version)
- Python 3
- K40 Whisperer dependencies (PyMuPDF, PIL, etc.)

## Advantages of This Workflow

✅ Use Inkscape's powerful editing tools
✅ No file format parsing issues (no more SVG/DXF/CDR headaches)
✅ Consistent 1000 DPI rendering
✅ Simple, clean separation: Design vs Control
✅ Works with ANY Inkscape design

## Next Steps

Try it out with a simple test:
1. Draw a circle in Inkscape
2. Select it
3. Call the K40 Whisperer extension
4. See it appear in K40 Whisperer ready to laser!
