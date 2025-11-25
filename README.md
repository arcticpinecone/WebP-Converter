# PNG to WebP Converter

A cross-platform GUI application for batch converting PNG (and other image formats) to WebP format using Google's `cwebp` encoder.

## Features

- **Batch Conversion**: Convert single files, multiple files, or entire folders
- **Dual Conversion Modes**: Support for both lossy and lossless WebP encoding
- **Smart File Discovery**: Automatic detection of PNG, JPEG, TIFF, and BMP files
- **Directory Structure Preservation**: Maintain folder hierarchy in output
- **Timestamp Folders**: Optional timestamped output directories
- **Progress Tracking**: Real-time progress bar and detailed logging
- **Overwrite Protection**: Configurable file overwrite behavior with batch decisions
- **File Logging**: Persistent log file for all conversions
- **Comprehensive Settings**: Full control over conversion parameters
- **Safety Features**: Triple-safety mechanism for delete operations

## Requirements

- **Python**: 3.11+ (recommended) or 3.7+ with tomli
- **cwebp**: Google's WebP encoder executable
- **Dependencies**: See `requirements.txt`

## Installation

### Clone or download this repository

   Suggested to then create a virtual environment:

   ```bash
   python -m venv venv
   venv\Scripts\activate
   python -m pip install --upgrade pip
   ```

### Install Python dependencies

   ```bash
      pip install -r requirements.txt
   ```

### Download and install cwebp

- Visit: <https://developers.google.com/speed/webp/download>
- Download the appropriate version for your OS.
- Extract and note the path to `cwebp.exe` (Windows) or `cwebp` (macOS/Linux)

## Usage

### First Run

1. **Run the application:**

   ```bash
   python png2webp.py
   ```

2. **Configure cwebp path:**
   - If `cwebp` is not found, the app will show an error and open the config directory
   - Edit `config.toml` and set the correct path to your `cwebp` executable. You can also set it in PATH for your user environmental variable.
   - Example (Windows): `cwebp_executable = "C:\\Users\\YourName\\Apps\\WebP_Google\\bin\\cwebp.exe"`
   - Example (Linux/Mac): `cwebp_executable = "/usr/local/bin/cwebp"`

3. **Restart the application**

### Converting Files

1. **Select Input:**
   - Click "Browse Single File" for one file
   - Click "Browse Multiple Files" for selecting multiple files
   - Click "Browse Folder" to convert all images in a directory

2. **Configure Conversion:**
   - Choose **Lossy** or **Lossless** mode
   - Adjust quality (0-100) for lossy mode
   - Toggle timestamped folders (creates `YYYY-MM-DD_HHMMSS` subdirectories)
   - Toggle preserve folder structure

3. **Click Convert:**
   - Monitor progress in the log output
   - View real-time conversion status
   - Cancel anytime with the Cancel button

4. **View Results:**
   - Click "Open Output Folder" to see converted files
   - Check the log panel for detailed conversion results
   - Review `png2webp.log` for persistent records

## Configuration

The application stores settings in `config.toml`. You can edit this file directly or use the Settings dialog in the app.

### Configuration Sections

#### `[paths]`

- `cwebp_executable`: Path to cwebp binary
- `output_directory`: Default output location
- `remember_last_directory`: Remember last used directory

#### `[conversion]`

- `quality`: Default lossy quality (0-100)
- `use_lossless`: Default to lossless mode
- `use_timestamp_folders`: Create timestamped subdirectories
- `timestamp_format`: Format for timestamps

#### `[files]`

- `case_sensitive_filter`: Match file extensions case-sensitively
- `support_additional_formats`: Enable JPEG, TIFF, BMP conversion
- `recursive_folder_scan`: Include subdirectories
- `preserve_directory_structure`: Maintain folder hierarchy

#### `[output]`

- `overwrite_existing`: Automatically overwrite existing files
- `delete_originals_after_conversion`: Delete source files (⚠️ use with caution!)

#### `[logging]`

- `enable_file_logging`: Write to log file
- `log_file_path`: Path to log file

## Advanced Features

### Batch Overwrite Decisions

When converting files that already exist as WebP:

- First conflict shows a dialog with "Apply to all" checkbox
- Choose: **Overwrite**, **Skip**, or **Cancel All**
- If "Apply to all" is checked, the choice applies to remaining files

### Delete Originals (Safety Features)

If enabled, the app will:

1. Only delete files that converted successfully
2. Show a confirmation dialog listing files to be deleted
3. Require explicit confirmation even if checkbox is enabled
4. Log all deletions to the log file

⚠️ **Warning**: This action is **PERMANENT** and cannot be undone!

### File Logging

All conversions are logged with timestamps:

- Success: Input/output paths and file sizes
- Failures: Error messages from cwebp
- Deletions: List of deleted original files

Example log entry:

```log
[2025-11-25 19:30:15] SUCCESS: C:\images\photo.png → C:\output\2025-11-25_193015\photo.webp (1.2 MB → 486 KB)
```

## Settings Dialog

Access via the **Settings** button to configure:

- **Paths**: cwebp location, output directory
- **Conversion**: Default quality, timestamp format
- **Files**: File filters, recursion, structure preservation
- **Output**: Overwrite behavior, delete options, logging

Click **Restore Defaults** to reset all settings to factory defaults.

## Troubleshooting

### "cwebp not found" Error

**Solution:**

1. Download cwebp from <https://developers.google.com/speed/webp/download>
   - [Installation instructions](https://developers.google.com/speed/webp/docs/precompiled)
   - [Official Downloads Repository](https://storage.googleapis.com/downloads.webmproject.org/releases/webp/index.html)
2. Extract the archive
3. Update `config.toml` with the correct path
4. Restart the application

### Output Directory Not Writable

**Solution:**

- Ensure you have write permissions to the output directory
- Try selecting a different output directory in Settings
- On Windows, avoid system directories like `C:\Windows`

### Conversion Fails for Some Files

**Possible causes:**

- Corrupted or invalid image files
- Unsupported image format (check cwebp documentation)
- File permissions

**Solution:**

- Check the log output for specific error messages
- Review `png2webp.log` for details
- Test the problematic file manually with cwebp

### GUI Freezes During Conversion

**Note:** This should not happen! The conversion runs in a background thread.

**If it does:**

- Report as a bug
- Check system resources (RAM, CPU)
- Try converting fewer files at once

## Command-Line cwebp Reference

The app uses these cwebp commands:

**Lossy:**

```bash
cwebp -q 82 "input.png" -o "output.webp"
```

**Lossless:**

```bash
cwebp -lossless "input.png" -o "output.webp"
```

See `cwebp-help.md` for full cwebp documentation.

## Platform Notes

### Windows

- Use `explorer` to open folders
- Config path: `config.toml` (same directory as script)

### macOS

- Use `open` to open folders
- Default cwebp path: `/usr/local/bin/cwebp`

### Linux

- Use `xdg-open` to open folders
- Install cwebp via package manager: `sudo apt install webp` (Debian/Ubuntu)

## License

MIT License - See source code header for details.

## Credits

- **WebP**: Developed by Google (<https://developers.google.com/speed/webp>)
- **GUI Framework**: Python tkinter (built-in)
- **Config Format**: TOML (<https://toml.io>)

## Support

For issues or questions:

1. Check this README
2. Review `cwebp-help.md` for encoder details
3. Inspect `png2webp.log` for error details
4. Check cwebp documentation

## Version History

### 1.0.0 (2025-11-25)

- Initial release
- Full GUI implementation
- Batch conversion support
- Lossy/lossless modes
- Comprehensive settings
- File logging
- Safety features
