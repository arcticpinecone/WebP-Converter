#!/usr/bin/env python3
"""
PNG to WebP Converter Tool
==========================

A cross-platform GUI application for batch converting PNG (and other) images
to WebP format using Google's cwebp encoder.

Author: arcticpinecone
Created: 2025-11-25
Python Version: 3.11+
License: MIT

Dependencies:
    - tkinter (built-in)
    - tomli / tomli_w (TOML config)
    - cwebp executable (external)

Usage:
    python png2webp.py
"""

import sys
import os
import subprocess
import threading
import queue
from pathlib import Path
from datetime import datetime
from typing import List, Dict, Tuple, Optional
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, scrolledtext

# TOML handling - use built-in for Python 3.11+, fallback to tomli for older versions
try:
    import tomllib
except ImportError:
    import tomli as tomllib

import tomli_w


# ============================================================================
# CONFIGURATION MANAGEMENT
# ============================================================================

class Config:
    """Handles TOML configuration file management."""

    DEFAULT_CONFIG = {
        "paths": {
            "cwebp_executable": "C:\\Users\\user\\Apps\\WebP_Google\\bin\\cwebp.exe" if sys.platform == "win32" else "/usr/local/bin/cwebp",
            "output_directory": "C:\\temp\\output" if sys.platform == "win32" else "~/output",
            "remember_last_directory": True,
        },
        "conversion": {
            "quality": 82,
            "use_lossless": False,
            "use_timestamp_folders": True,
            "timestamp_format": "YYYY-MM-DD_HHMMSS",
        },
        "files": {
            "case_sensitive_filter": False,
            "support_additional_formats": True,
            "recursive_folder_scan": True,
            "preserve_directory_structure": True,
        },
        "output": {
            "overwrite_existing": False,
            "delete_originals_after_conversion": False,
        },
        "logging": {
            "enable_file_logging": True,
            "log_file_path": "png2webp.log",
        }
    }

    def __init__(self, config_path: Path = None):
        """Initialize config manager with path to config file."""
        if config_path is None:
            config_path = Path(__file__).parent / "config.toml"

        self.config_path = config_path
        self.data = self._load_or_create()

    def _load_or_create(self) -> dict:
        """Load existing config or create default."""
        if self.config_path.exists():
            try:
                with open(self.config_path, "rb") as f:
                    return tomllib.load(f)
            except Exception as e:
                print(f"Error loading config: {e}")
                print("Using default configuration...")
                return self.DEFAULT_CONFIG.copy()
        else:
            # Create default config file
            self._save(self.DEFAULT_CONFIG)
            return self.DEFAULT_CONFIG.copy()

    def _save(self, data: dict):
        """Save configuration to file."""
        try:
            with open(self.config_path, "wb") as f:
                tomli_w.dump(data, f)
        except Exception as e:
            print(f"Error saving config: {e}")

    def save(self):
        """Save current configuration."""
        self._save(self.data)

    def get(self, section: str, key: str, default=None):
        """Get configuration value."""
        return self.data.get(section, {}).get(key, default)

    def set(self, section: str, key: str, value):
        """Set configuration value."""
        if section not in self.data:
            self.data[section] = {}
        self.data[section][key] = value

    def restore_defaults(self):
        """Restore default configuration."""
        self.data = self.DEFAULT_CONFIG.copy()
        self._save(self.data)


# ============================================================================
# CWEBP VALIDATION
# ============================================================================

def validate_cwebp(config: Config) -> Tuple[bool, str]:
    """
    Validate that cwebp executable exists and is functional.

    Returns:
        (success: bool, message: str)
    """
    cwebp_path = config.get("paths", "cwebp_executable")

    # Check if file exists
    if not Path(cwebp_path).exists():
        return False, f"cwebp executable not found at:\n{cwebp_path}"

    # Try to execute cwebp -version
    try:
        result = subprocess.run(
            [cwebp_path, "-version"],
            capture_output=True,
            text=True,
            timeout=5
        )
        if result.returncode == 0:
            # Extract version from output
            version_info = result.stdout.split('\n')[0] if result.stdout else "Unknown version"
            return True, f"Found: {version_info}"
        else:
            return False, f"cwebp executable failed to run:\n{result.stderr}"
    except subprocess.TimeoutExpired:
        return False, "cwebp executable timed out"
    except Exception as e:
        return False, f"Error executing cwebp:\n{str(e)}"


def show_cwebp_error_and_exit(config: Config, error_msg: str):
    """Show error dialog for cwebp validation failure and exit."""
    root = tk.Tk()
    root.withdraw()  # Hide main window

    messagebox.showerror(
        "Configuration Error",
        f"{error_msg}\n\n"
        f"Please update the path in config.toml\n"
        f"Opening config directory..."
    )

    # Open config directory in file explorer
    config_dir = config.config_path.parent
    if sys.platform == "win32":
        subprocess.run(["explorer", str(config_dir)])
    elif sys.platform == "darwin":
        subprocess.run(["open", str(config_dir)])
    else:  # Linux
        subprocess.run(["xdg-open", str(config_dir)])

    root.destroy()
    sys.exit(1)


# ============================================================================
# FILE DISCOVERY
# ============================================================================

class FileInfo:
    """Information about a file to be converted."""

    def __init__(self, full_path: Path, relative_path: Path = None, base_dir: Path = None):
        self.full_path = full_path
        self.relative_path = relative_path or Path(full_path.name)
        self.base_dir = base_dir or full_path.parent
        self.size = full_path.stat().st_size if full_path.exists() else 0
        self.selected = True  # Default to selected

    def size_str(self) -> str:
        """Return human-readable size string."""
        size = self.size
        for unit in ['B', 'KB', 'MB', 'GB']:
            if size < 1024.0:
                return f"{size:.1f} {unit}"
            size /= 1024.0
        return f"{size:.1f} TB"


def discover_files(paths: List[Path], config: Config) -> List[FileInfo]:
    """
    Discover files to convert from given paths.

    Args:
        paths: List of file or directory paths
        config: Configuration object

    Returns:
        List of FileInfo objects
    """
    # Use dict to deduplicate by resolved path (prevents duplicates on case-insensitive filesystems)
    files_dict = {}

    # Get configuration
    case_sensitive = config.get("files", "case_sensitive_filter", False)
    support_additional = config.get("files", "support_additional_formats", True)
    recursive = config.get("files", "recursive_folder_scan", True)

    # Build extension list
    extensions = ['.png']
    if support_additional:
        extensions.extend(['.jpg', '.jpeg', '.tif', '.tiff', '.bmp'])

    # Handle case sensitivity
    if not case_sensitive:
        # Add uppercase and mixed case variants
        all_extensions = []
        for ext in extensions:
            all_extensions.append(ext.lower())
            all_extensions.append(ext.upper())
            if len(ext) > 1:
                all_extensions.append(ext[0].lower() + ext[1:].upper())  # .pNg
        extensions = all_extensions

    for path in paths:
        path = Path(path)

        if path.is_file():
            # Single file
            if path.suffix in extensions:
                resolved = path.resolve()
                files_dict[resolved] = FileInfo(path, Path(path.name), path.parent)

        elif path.is_dir():
            # Directory
            if recursive:
                # Recursive scan
                for ext in extensions:
                    for file_path in path.rglob(f"*{ext}"):
                        if file_path.is_file():
                            resolved = file_path.resolve()
                            if resolved not in files_dict:
                                relative = file_path.relative_to(path)
                                files_dict[resolved] = FileInfo(file_path, relative, path)
            else:
                # Non-recursive scan
                for ext in extensions:
                    for file_path in path.glob(f"*{ext}"):
                        if file_path.is_file():
                            resolved = file_path.resolve()
                            if resolved not in files_dict:
                                files_dict[resolved] = FileInfo(file_path, Path(file_path.name), path)

    # Convert to list and sort by full path
    files = list(files_dict.values())
    files.sort(key=lambda f: str(f.full_path))

    return files


# ============================================================================
# OUTPUT PATH CONSTRUCTION
# ============================================================================

def build_output_path(
    file_info: FileInfo,
    config: Config,
    timestamp_folder: Optional[str] = None
) -> Path:
    """
    Build output path for converted file.

    Args:
        file_info: Input file information
        config: Configuration object
        timestamp_folder: Optional timestamp folder name (created once per batch)

    Returns:
        Path object for output file
    """
    base_output = Path(config.get("paths", "output_directory"))

    # Add timestamp folder if enabled
    if timestamp_folder:
        base_output = base_output / timestamp_folder

    # Preserve directory structure if enabled
    if config.get("files", "preserve_directory_structure", True):
        # Use relative path from original location
        output_dir = base_output / file_info.relative_path.parent
    else:
        output_dir = base_output

    # Create output directory if it doesn't exist
    output_dir.mkdir(parents=True, exist_ok=True)

    # Change extension to .webp
    output_filename = file_info.full_path.stem + ".webp"
    output_path = output_dir / output_filename

    return output_path


def create_timestamp_folder() -> str:
    """Create timestamp folder name in YYYY-MM-DD_HHMMSS format."""
    now = datetime.now()
    return now.strftime("%Y-%m-%d_%H%M%S")


# ============================================================================
# CONVERSION ENGINE
# ============================================================================

class ConversionResult:
    """Result of a file conversion."""

    def __init__(
        self,
        input_file: FileInfo,
        success: bool,
        output_path: Optional[Path] = None,
        error_msg: str = "",
        output_size: int = 0
    ):
        self.input_file = input_file
        self.success = success
        self.output_path = output_path
        self.error_msg = error_msg
        self.output_size = output_size


def convert_file(
    file_info: FileInfo,
    output_path: Path,
    config: Config
) -> ConversionResult:
    """
    Convert a single file to WebP format.

    Args:
        file_info: Input file information
        output_path: Output file path
        config: Configuration object

    Returns:
        ConversionResult object
    """
    cwebp_path = config.get("paths", "cwebp_executable")
    use_lossless = config.get("conversion", "use_lossless", False)
    quality = config.get("conversion", "quality", 82)

    # Build command
    cmd = [cwebp_path]

    if use_lossless:
        cmd.append("-lossless")
    else:
        cmd.extend(["-q", str(quality)])

    cmd.extend([str(file_info.full_path), "-o", str(output_path)])

    # Execute conversion
    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=30
        )

        if result.returncode == 0:
            # Success
            output_size = output_path.stat().st_size if output_path.exists() else 0
            return ConversionResult(
                file_info,
                True,
                output_path,
                "",
                output_size
            )
        else:
            # Failed
            error_msg = result.stderr.strip() if result.stderr else "Unknown error"
            return ConversionResult(file_info, False, None, error_msg)

    except subprocess.TimeoutExpired:
        return ConversionResult(file_info, False, None, "Conversion timed out (30s)")
    except Exception as e:
        return ConversionResult(file_info, False, None, str(e))


# ============================================================================
# DIALOG CLASSES
# ============================================================================

class OverwriteDialog:
    """Custom dialog for file overwrite confirmation with 'Apply to all' option."""

    def __init__(self, parent: tk.Tk, filename: str, output_path: Path):
        self.parent = parent
        self.filename = filename
        self.output_path = output_path
        self.choice = "skip"
        self.apply_to_all = False

        self.dialog = tk.Toplevel(parent)
        self.dialog.title("File Exists")
        self.dialog.transient(parent)
        self.dialog.grab_set()

        # Center dialog on parent
        self.dialog.geometry("500x240")
        self.dialog.resizable(False, False)

        # Message
        message = f"The file already exists:\n\n{output_path}\n\nWhat would you like to do?"
        message_label = tk.Label(self.dialog, text=message, wraplength=450, justify=tk.LEFT, font=('Segoe UI', 10))
        message_label.pack(pady=20, padx=20)

        # Apply to all checkbox
        self.apply_to_all_var = tk.BooleanVar(value=False)
        check_frame = tk.Frame(self.dialog)
        check_frame.pack(pady=10)
        tk.Checkbutton(
            check_frame,
            text="Apply this choice to all conflicts",
            variable=self.apply_to_all_var,
            font=('Segoe UI', 10)
        ).pack()

        # Buttons with better visibility
        button_frame = tk.Frame(self.dialog)
        button_frame.pack(pady=15)

        # Use regular tk.Button with explicit styling for better visibility
        tk.Button(
            button_frame,
            text="Overwrite",
            command=self._overwrite,
            width=12,
            height=2,
            font=('Segoe UI', 10, 'bold'),
            bg='#4CAF50',
            fg='white',
            activebackground='#45a049'
        ).pack(side=tk.LEFT, padx=10)

        tk.Button(
            button_frame,
            text="Skip",
            command=self._skip,
            width=12,
            height=2,
            font=('Segoe UI', 10, 'bold'),
            bg='#FFC107',
            fg='black',
            activebackground='#FFB300'
        ).pack(side=tk.LEFT, padx=10)

        tk.Button(
            button_frame,
            text="Cancel All",
            command=self._cancel,
            width=12,
            height=2,
            font=('Segoe UI', 10, 'bold'),
            bg='#f44336',
            fg='white',
            activebackground='#da190b'
        ).pack(side=tk.LEFT, padx=10)

        # Make dialog modal
        self.dialog.protocol("WM_DELETE_WINDOW", self._cancel)

    def _overwrite(self):
        self.choice = "overwrite"
        self.apply_to_all = self.apply_to_all_var.get()
        self.dialog.destroy()

    def _skip(self):
        self.choice = "skip"
        self.apply_to_all = self.apply_to_all_var.get()
        self.dialog.destroy()

    def _cancel(self):
        self.choice = "cancel"
        self.apply_to_all = False
        self.dialog.destroy()

    def show(self) -> Tuple[str, bool]:
        """Show dialog and return (choice, apply_to_all)."""
        self.dialog.wait_window()
        return self.choice, self.apply_to_all


class SettingsDialog:
    """Settings dialog for editing configuration."""

    def __init__(self, parent: tk.Tk, config: Config):
        self.parent = parent
        self.config = config
        self.result = False

        self.dialog = tk.Toplevel(parent)
        self.dialog.title("Settings")
        self.dialog.transient(parent)
        self.dialog.grab_set()
        self.dialog.geometry("600x500")

        # Create notebook for tabs
        notebook = ttk.Notebook(self.dialog)
        notebook.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)

        # Paths tab
        paths_frame = ttk.Frame(notebook, padding=10)
        notebook.add(paths_frame, text="Paths")
        self._create_paths_tab(paths_frame)

        # Conversion tab
        conversion_frame = ttk.Frame(notebook, padding=10)
        notebook.add(conversion_frame, text="Conversion")
        self._create_conversion_tab(conversion_frame)

        # Files tab
        files_frame = ttk.Frame(notebook, padding=10)
        notebook.add(files_frame, text="Files")
        self._create_files_tab(files_frame)

        # Output tab
        output_frame = ttk.Frame(notebook, padding=10)
        notebook.add(output_frame, text="Output")
        self._create_output_tab(output_frame)

        # Buttons
        button_frame = ttk.Frame(self.dialog)
        button_frame.pack(pady=10)

        ttk.Button(button_frame, text="Save", command=self._save).pack(side=tk.LEFT, padx=5)
        ttk.Button(button_frame, text="Restore Defaults", command=self._restore_defaults).pack(side=tk.LEFT, padx=5)
        ttk.Button(button_frame, text="Cancel", command=self._cancel).pack(side=tk.LEFT, padx=5)

    def _create_paths_tab(self, parent):
        """Create paths configuration tab."""
        row = 0

        # cwebp executable
        ttk.Label(parent, text="cwebp Executable:").grid(row=row, column=0, sticky=tk.W, pady=5)
        self.cwebp_path_var = tk.StringVar(value=self.config.get("paths", "cwebp_executable", ""))
        entry = ttk.Entry(parent, textvariable=self.cwebp_path_var, width=50)
        entry.grid(row=row, column=1, sticky=(tk.W, tk.E), pady=5, padx=5)
        ttk.Button(parent, text="Browse...", command=self._browse_cwebp).grid(row=row, column=2, pady=5)
        row += 1

        # Output directory
        ttk.Label(parent, text="Output Directory:").grid(row=row, column=0, sticky=tk.W, pady=5)
        self.output_dir_var = tk.StringVar(value=self.config.get("paths", "output_directory", ""))
        entry = ttk.Entry(parent, textvariable=self.output_dir_var, width=50)
        entry.grid(row=row, column=1, sticky=(tk.W, tk.E), pady=5, padx=5)
        ttk.Button(parent, text="Browse...", command=self._browse_output_dir).grid(row=row, column=2, pady=5)
        row += 1

        # Remember last directory
        self.remember_dir_var = tk.BooleanVar(value=self.config.get("paths", "remember_last_directory", True))
        ttk.Checkbutton(parent, text="Remember last used directory", variable=self.remember_dir_var).grid(
            row=row, column=0, columnspan=3, sticky=tk.W, pady=5
        )

        parent.columnconfigure(1, weight=1)

    def _create_conversion_tab(self, parent):
        """Create conversion settings tab."""
        row = 0

        # Default quality
        ttk.Label(parent, text="Default Quality (lossy):").grid(row=row, column=0, sticky=tk.W, pady=5)
        self.quality_var = tk.IntVar(value=self.config.get("conversion", "quality", 82))
        ttk.Spinbox(parent, from_=0, to=100, textvariable=self.quality_var, width=10).grid(
            row=row, column=1, sticky=tk.W, pady=5, padx=5
        )
        ttk.Label(parent, text="(0-100)").grid(row=row, column=2, sticky=tk.W)
        row += 1

        # Timestamp format
        ttk.Label(parent, text="Timestamp Format:").grid(row=row, column=0, sticky=tk.W, pady=5)
        self.timestamp_format_var = tk.StringVar(value=self.config.get("conversion", "timestamp_format", "YYYY-MM-DD_HHMMSS"))
        formats = ["YYYY-MM-DD_HHMMSS", "YYYY-MM-DDTHH-MM-SS"]
        ttk.Combobox(parent, textvariable=self.timestamp_format_var, values=formats, state="readonly", width=25).grid(
            row=row, column=1, sticky=tk.W, pady=5, padx=5
        )

    def _create_files_tab(self, parent):
        """Create files settings tab."""
        row = 0

        self.case_sensitive_var = tk.BooleanVar(value=self.config.get("files", "case_sensitive_filter", False))
        ttk.Checkbutton(parent, text="Case-sensitive file extension filter", variable=self.case_sensitive_var).grid(
            row=row, column=0, sticky=tk.W, pady=5
        )
        row += 1

        self.additional_formats_var = tk.BooleanVar(value=self.config.get("files", "support_additional_formats", True))
        ttk.Checkbutton(parent, text="Support additional formats (JPEG, TIFF, BMP)", variable=self.additional_formats_var).grid(
            row=row, column=0, sticky=tk.W, pady=5
        )
        row += 1

        self.recursive_scan_var = tk.BooleanVar(value=self.config.get("files", "recursive_folder_scan", True))
        ttk.Checkbutton(parent, text="Recursive folder scanning (include subfolders)", variable=self.recursive_scan_var).grid(
            row=row, column=0, sticky=tk.W, pady=5
        )
        row += 1

        self.preserve_structure_var = tk.BooleanVar(value=self.config.get("files", "preserve_directory_structure", True))
        ttk.Checkbutton(parent, text="Preserve directory structure in output", variable=self.preserve_structure_var).grid(
            row=row, column=0, sticky=tk.W, pady=5
        )

    def _create_output_tab(self, parent):
        """Create output settings tab."""
        row = 0

        self.overwrite_var = tk.BooleanVar(value=self.config.get("output", "overwrite_existing", False))
        ttk.Checkbutton(parent, text="Overwrite existing files without asking", variable=self.overwrite_var).grid(
            row=row, column=0, sticky=tk.W, pady=5
        )
        row += 1

        self.delete_originals_var = tk.BooleanVar(value=self.config.get("output", "delete_originals_after_conversion", False))
        ttk.Checkbutton(parent, text="Delete original files after successful conversion", variable=self.delete_originals_var).grid(
            row=row, column=0, sticky=tk.W, pady=5
        )
        ttk.Label(parent, text="⚠️ WARNING: This will permanently delete your original files!", foreground="red").grid(
            row=row+1, column=0, sticky=tk.W, pady=2, padx=20
        )
        row += 2

        # Logging
        ttk.Separator(parent, orient=tk.HORIZONTAL).grid(row=row, column=0, sticky=(tk.W, tk.E), pady=10)
        row += 1

        self.enable_logging_var = tk.BooleanVar(value=self.config.get("logging", "enable_file_logging", True))
        ttk.Checkbutton(parent, text="Enable file logging", variable=self.enable_logging_var).grid(
            row=row, column=0, sticky=tk.W, pady=5
        )
        row += 1

        ttk.Label(parent, text="Log File Path:").grid(row=row, column=0, sticky=tk.W, pady=5)
        self.log_path_var = tk.StringVar(value=self.config.get("logging", "log_file_path", "png2webp.log"))
        ttk.Entry(parent, textvariable=self.log_path_var, width=40).grid(
            row=row+1, column=0, sticky=tk.W, pady=5, padx=20
        )

    def _browse_cwebp(self):
        """Browse for cwebp executable."""
        filename = filedialog.askopenfilename(
            title="Select cwebp Executable",
            filetypes=[("Executable files", "*.exe"), ("All files", "*.*")]
        )
        if filename:
            self.cwebp_path_var.set(filename)

    def _browse_output_dir(self):
        """Browse for output directory."""
        folder = filedialog.askdirectory(title="Select Output Directory")
        if folder:
            self.output_dir_var.set(folder)

    def _save(self):
        """Save settings."""
        # Paths
        self.config.set("paths", "cwebp_executable", self.cwebp_path_var.get())
        self.config.set("paths", "output_directory", self.output_dir_var.get())
        self.config.set("paths", "remember_last_directory", self.remember_dir_var.get())

        # Conversion
        self.config.set("conversion", "quality", self.quality_var.get())
        self.config.set("conversion", "timestamp_format", self.timestamp_format_var.get())

        # Files
        self.config.set("files", "case_sensitive_filter", self.case_sensitive_var.get())
        self.config.set("files", "support_additional_formats", self.additional_formats_var.get())
        self.config.set("files", "recursive_folder_scan", self.recursive_scan_var.get())
        self.config.set("files", "preserve_directory_structure", self.preserve_structure_var.get())

        # Output
        self.config.set("output", "overwrite_existing", self.overwrite_var.get())
        self.config.set("output", "delete_originals_after_conversion", self.delete_originals_var.get())

        # Logging
        self.config.set("logging", "enable_file_logging", self.enable_logging_var.get())
        self.config.set("logging", "log_file_path", self.log_path_var.get())

        self.config.save()
        self.result = True
        self.dialog.destroy()

    def _restore_defaults(self):
        """Restore default settings."""
        if messagebox.askyesno("Restore Defaults", "Are you sure you want to restore default settings?"):
            self.config.restore_defaults()
            # Reload values
            self.cwebp_path_var.set(self.config.get("paths", "cwebp_executable", ""))
            self.output_dir_var.set(self.config.get("paths", "output_directory", ""))
            self.remember_dir_var.set(self.config.get("paths", "remember_last_directory", True))
            self.quality_var.set(self.config.get("conversion", "quality", 82))
            self.timestamp_format_var.set(self.config.get("conversion", "timestamp_format", "YYYY-MM-DD_HHMMSS"))
            self.case_sensitive_var.set(self.config.get("files", "case_sensitive_filter", False))
            self.additional_formats_var.set(self.config.get("files", "support_additional_formats", True))
            self.recursive_scan_var.set(self.config.get("files", "recursive_folder_scan", True))
            self.preserve_structure_var.set(self.config.get("files", "preserve_directory_structure", True))
            self.overwrite_var.set(self.config.get("output", "overwrite_existing", False))
            self.delete_originals_var.set(self.config.get("output", "delete_originals_after_conversion", False))
            self.enable_logging_var.set(self.config.get("logging", "enable_file_logging", True))
            self.log_path_var.set(self.config.get("logging", "log_file_path", "png2webp.log"))

    def _cancel(self):
        """Cancel dialog."""
        self.result = False
        self.dialog.destroy()

    def show(self) -> bool:
        """Show dialog and return True if saved."""
        self.dialog.wait_window()
        return self.result


# ============================================================================
# MAIN APPLICATION
# ============================================================================

class WebPConverterApp:
    """Main application class."""

    def __init__(self, root: tk.Tk, config: Config):
        self.root = root
        self.config = config

        # Application state
        self.files: List[FileInfo] = []
        self.converting = False
        self.cancel_flag = threading.Event()
        self.progress_queue = queue.Queue()

        # Session state for overwrite decisions
        self.overwrite_choice = None  # None, "overwrite", or "skip"
        self.overwrite_apply_to_all = False

        # Setup UI
        self._setup_ui()

        # Start queue polling
        self._poll_queue()

    def _setup_ui(self):
        """Setup the user interface."""
        self.root.title("PNG to WebP Converter")
        self.root.geometry("800x700")

        # Main container
        main_frame = ttk.Frame(self.root, padding="10")
        main_frame.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))

        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(0, weight=1)
        main_frame.columnconfigure(0, weight=1)
        main_frame.rowconfigure(2, weight=1)

        # Input Selection Section
        input_frame = ttk.LabelFrame(main_frame, text="Input Selection", padding="5")
        input_frame.grid(row=0, column=0, sticky=(tk.W, tk.E), pady=(0, 10))
        input_frame.columnconfigure(3, weight=1)

        ttk.Button(input_frame, text="Browse Single File", command=self._browse_single_file).grid(row=0, column=0, padx=2)
        ttk.Button(input_frame, text="Browse Multiple Files", command=self._browse_multiple_files).grid(row=0, column=1, padx=2)
        ttk.Button(input_frame, text="Browse Folder", command=self._browse_folder).grid(row=0, column=2, padx=2)

        self.selected_path_var = tk.StringVar(value="No files selected")
        ttk.Label(input_frame, textvariable=self.selected_path_var).grid(row=0, column=3, sticky=(tk.W, tk.E), padx=10)

        # Files to Convert Section
        files_frame = ttk.LabelFrame(main_frame, text="Files to Convert", padding="5")
        files_frame.grid(row=1, column=0, sticky=(tk.W, tk.E), pady=(0, 10))
        files_frame.columnconfigure(0, weight=1)

        # File count and selection buttons
        button_frame = ttk.Frame(files_frame)
        button_frame.grid(row=0, column=0, sticky=(tk.W, tk.E), pady=(0, 5))
        button_frame.columnconfigure(0, weight=1)

        self.file_count_var = tk.StringVar(value="0 files selected")
        ttk.Label(button_frame, textvariable=self.file_count_var).grid(row=0, column=0, sticky=tk.W)
        ttk.Button(button_frame, text="Select All", command=self._select_all).grid(row=0, column=1, padx=2)
        ttk.Button(button_frame, text="Deselect All", command=self._deselect_all).grid(row=0, column=2, padx=2)

        # Treeview for file list with checkboxes
        tree_frame = ttk.Frame(files_frame)
        tree_frame.grid(row=1, column=0, sticky=(tk.W, tk.E, tk.N, tk.S), pady=(0, 5))
        tree_frame.columnconfigure(0, weight=1)
        tree_frame.rowconfigure(0, weight=1)

        self.file_tree = ttk.Treeview(tree_frame, columns=('Selected', 'Path', 'Size'), show='tree headings', height=10)
        self.file_tree.heading('#0', text='')
        self.file_tree.heading('Selected', text='✓')
        self.file_tree.heading('Path', text='File Path')
        self.file_tree.heading('Size', text='Size')

        self.file_tree.column('#0', width=0, stretch=False)  # Hide tree column
        self.file_tree.column('Selected', width=30, anchor='center')
        self.file_tree.column('Path', width=500)
        self.file_tree.column('Size', width=100, anchor='e')

        self.file_tree.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))

        # Add scrollbar
        scrollbar = ttk.Scrollbar(tree_frame, orient=tk.VERTICAL, command=self.file_tree.yview)
        scrollbar.grid(row=0, column=1, sticky=(tk.N, tk.S))
        self.file_tree.configure(yscrollcommand=scrollbar.set)

        # Bind click event to toggle selection
        self.file_tree.bind('<Button-1>', self._on_tree_click)

        files_frame.rowconfigure(1, weight=1)

        # Conversion Settings Section
        settings_frame = ttk.LabelFrame(main_frame, text="Conversion Settings", padding="5")
        settings_frame.grid(row=2, column=0, sticky=(tk.W, tk.E), pady=(0, 10))

        # Lossy/Lossless radio buttons
        self.conversion_mode = tk.StringVar(value="lossy" if not self.config.get("conversion", "use_lossless") else "lossless")

        mode_frame = ttk.Frame(settings_frame)
        mode_frame.grid(row=0, column=0, sticky=tk.W, pady=2)

        ttk.Radiobutton(mode_frame, text="Lossy", variable=self.conversion_mode, value="lossy", command=self._update_quality_state).pack(side=tk.LEFT, padx=5)

        ttk.Label(mode_frame, text="Quality:").pack(side=tk.LEFT, padx=(10, 2))
        self.quality_var = tk.IntVar(value=self.config.get("conversion", "quality", 82))
        self.quality_spinbox = ttk.Spinbox(mode_frame, from_=0, to=100, textvariable=self.quality_var, width=5)
        self.quality_spinbox.pack(side=tk.LEFT, padx=2)
        ttk.Label(mode_frame, text="(0-100)").pack(side=tk.LEFT, padx=2)

        ttk.Radiobutton(mode_frame, text="Lossless", variable=self.conversion_mode, value="lossless", command=self._update_quality_state).pack(side=tk.LEFT, padx=(20, 5))

        # Checkboxes
        self.use_timestamp_folders = tk.BooleanVar(value=self.config.get("conversion", "use_timestamp_folders", True))
        ttk.Checkbutton(settings_frame, text="Create timestamped folders", variable=self.use_timestamp_folders).grid(row=1, column=0, sticky=tk.W, pady=2)

        self.preserve_structure = tk.BooleanVar(value=self.config.get("files", "preserve_directory_structure", True))
        ttk.Checkbutton(settings_frame, text="Preserve folder structure", variable=self.preserve_structure).grid(row=2, column=0, sticky=tk.W, pady=2)

        # Output Behavior Section
        output_frame = ttk.LabelFrame(main_frame, text="Output Behavior", padding="5")
        output_frame.grid(row=3, column=0, sticky=(tk.W, tk.E), pady=(0, 10))

        self.overwrite_without_asking = tk.BooleanVar(value=self.config.get("output", "overwrite_existing", False))
        ttk.Checkbutton(output_frame, text="Overwrite existing .webp files without asking", variable=self.overwrite_without_asking).grid(row=0, column=0, sticky=tk.W)

        # Log Output Section
        log_frame = ttk.LabelFrame(main_frame, text="Log Output", padding="5")
        log_frame.grid(row=4, column=0, sticky=(tk.W, tk.E, tk.N, tk.S), pady=(0, 10))
        log_frame.columnconfigure(0, weight=1)
        log_frame.rowconfigure(0, weight=1)

        self.log_text = scrolledtext.ScrolledText(log_frame, height=8, wrap=tk.WORD)
        self.log_text.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))
        self._log("Ready to convert...")

        # Progress Section
        progress_frame = ttk.Frame(main_frame)
        progress_frame.grid(row=5, column=0, sticky=(tk.W, tk.E), pady=(0, 10))
        progress_frame.columnconfigure(0, weight=1)

        self.progress_var = tk.DoubleVar(value=0)
        self.progress_bar = ttk.Progressbar(progress_frame, variable=self.progress_var, maximum=100)
        self.progress_bar.grid(row=0, column=0, sticky=(tk.W, tk.E), pady=2)

        self.progress_label_var = tk.StringVar(value="")
        ttk.Label(progress_frame, textvariable=self.progress_label_var).grid(row=1, column=0, sticky=tk.W)

        # Action Buttons
        button_frame = ttk.Frame(main_frame)
        button_frame.grid(row=6, column=0, sticky=(tk.W, tk.E))

        self.convert_button = ttk.Button(button_frame, text="Convert", command=self._start_conversion)
        self.convert_button.grid(row=0, column=0, padx=2)

        self.cancel_button = ttk.Button(button_frame, text="Cancel", command=self._cancel_conversion, state=tk.DISABLED)
        self.cancel_button.grid(row=0, column=1, padx=2)

        ttk.Button(button_frame, text="Open Output Folder", command=self._open_output_folder).grid(row=0, column=2, padx=2)
        ttk.Button(button_frame, text="Settings", command=self._open_settings).grid(row=0, column=3, padx=2)

        self._update_quality_state()

    def _update_quality_state(self):
        """Enable/disable quality spinbox based on conversion mode."""
        if self.conversion_mode.get() == "lossy":
            self.quality_spinbox.configure(state=tk.NORMAL)
        else:
            self.quality_spinbox.configure(state=tk.DISABLED)

    def _log(self, message: str, color: str = "black"):
        """Add message to log output."""
        self.log_text.configure(state=tk.NORMAL)
        self.log_text.insert(tk.END, message + "\n")
        self.log_text.configure(state=tk.DISABLED)
        self.log_text.see(tk.END)

    def _browse_single_file(self):
        """Browse for a single file."""
        filename = filedialog.askopenfilename(
            title="Select Image File",
            filetypes=[
                ("PNG files", "*.png"),
                ("All image files", "*.png *.jpg *.jpeg *.bmp *.tif *.tiff"),
                ("All files", "*.*")
            ]
        )

        if filename:
            self.files = discover_files([Path(filename)], self.config)
            self._update_file_list()
            self.selected_path_var.set(filename)

    def _browse_multiple_files(self):
        """Browse for multiple files."""
        filenames = filedialog.askopenfilenames(
            title="Select Image Files",
            filetypes=[
                ("PNG files", "*.png"),
                ("All image files", "*.png *.jpg *.jpeg *.bmp *.tif *.tiff"),
                ("All files", "*.*")
            ]
        )

        if filenames:
            self.files = discover_files([Path(f) for f in filenames], self.config)
            self._update_file_list()
            self.selected_path_var.set(f"{len(filenames)} files selected")

    def _browse_folder(self):
        """Browse for a folder."""
        folder = filedialog.askdirectory(title="Select Folder")

        if folder:
            self.files = discover_files([Path(folder)], self.config)
            self._update_file_list()
            self.selected_path_var.set(folder)

    def _update_file_list(self):
        """Update the file list display."""
        # Clear existing items
        for item in self.file_tree.get_children():
            self.file_tree.delete(item)

        # Add files to tree
        for idx, file_info in enumerate(self.files):
            checkbox = "✓" if file_info.selected else "☐"
            self.file_tree.insert(
                '',
                'end',
                iid=str(idx),
                values=(checkbox, str(file_info.full_path), file_info.size_str())
            )

        selected_count = sum(1 for f in self.files if f.selected)
        self.file_count_var.set(f"{selected_count} of {len(self.files)} files selected")

    def _on_tree_click(self, event):
        """Handle click on tree item to toggle selection."""
        region = self.file_tree.identify("region", event.x, event.y)
        if region == "cell":
            item = self.file_tree.identify_row(event.y)

            if item:
                # Toggle selection on any click
                idx = int(item)
                if 0 <= idx < len(self.files):
                    self.files[idx].selected = not self.files[idx].selected
                    self._update_file_list()

    def _select_all(self):
        """Select all files."""
        for file_info in self.files:
            file_info.selected = True
        self._update_file_list()

    def _deselect_all(self):
        """Deselect all files."""
        for file_info in self.files:
            file_info.selected = False
        self._update_file_list()

    def _start_conversion(self):
        """Start the conversion process."""
        selected_files = [f for f in self.files if f.selected]

        if not selected_files:
            messagebox.showwarning("No Files", "Please select at least one file to convert.")
            return

        # Update config from UI
        self.config.set("conversion", "use_lossless", self.conversion_mode.get() == "lossless")
        self.config.set("conversion", "quality", self.quality_var.get())
        self.config.set("conversion", "use_timestamp_folders", self.use_timestamp_folders.get())
        self.config.set("files", "preserve_directory_structure", self.preserve_structure.get())
        self.config.set("output", "overwrite_existing", self.overwrite_without_asking.get())

        # Start conversion in background thread
        self.converting = True
        self.cancel_flag.clear()
        self.overwrite_choice = None
        self.overwrite_apply_to_all = False

        self.convert_button.configure(state=tk.DISABLED)
        self.cancel_button.configure(state=tk.NORMAL)

        thread = threading.Thread(target=self._conversion_worker, args=(selected_files,))
        thread.daemon = True
        thread.start()

    def _conversion_worker(self, files: List[FileInfo]):
        """Worker thread for conversion process."""
        total_files = len(files)
        success_count = 0
        failure_count = 0
        skipped_count = 0
        successful_conversions = []

        # Create timestamp folder if enabled
        timestamp_folder = None
        if self.config.get("conversion", "use_timestamp_folders", True):
            timestamp_folder = create_timestamp_folder()
            self.progress_queue.put({"type": "log", "message": f"Output folder: {timestamp_folder}"})

        # Check if output directory is writable
        output_dir = Path(self.config.get("paths", "output_directory"))
        try:
            output_dir.mkdir(parents=True, exist_ok=True)
            if not os.access(str(output_dir), os.W_OK):
                self.progress_queue.put({"type": "log", "message": f"ERROR: Output directory is not writable: {output_dir}"})
                self.progress_queue.put({"type": "complete"})
                return
        except Exception as e:
            self.progress_queue.put({"type": "log", "message": f"ERROR: Cannot create output directory: {e}"})
            self.progress_queue.put({"type": "complete"})
            return

        # Process each file
        for idx, file_info in enumerate(files):
            if self.cancel_flag.is_set():
                self.progress_queue.put({"type": "log", "message": "Conversion cancelled by user"})
                break

            # Update progress
            progress_pct = (idx / total_files) * 100
            self.progress_queue.put({
                "type": "progress",
                "value": progress_pct,
                "label": f"Converting {idx + 1}/{total_files}: {file_info.full_path.name}"
            })

            # Build output path
            output_path = build_output_path(file_info, self.config, timestamp_folder)

            # Check if output file exists
            if output_path.exists():
                should_convert = self._handle_overwrite(file_info, output_path)
                if should_convert is None:  # Cancel all
                    self.progress_queue.put({"type": "log", "message": "Conversion cancelled by user"})
                    break
                elif not should_convert:  # Skip
                    skipped_count += 1
                    self.progress_queue.put({"type": "log", "message": f"⊘ Skipped: {file_info.full_path.name}"})
                    continue

            # Convert the file
            result = convert_file(file_info, output_path, self.config)

            if result.success:
                success_count += 1
                successful_conversions.append(result)
                input_size_str = file_info.size_str()
                output_size_str = FileInfo(output_path).size_str()
                self.progress_queue.put({
                    "type": "log",
                    "message": f"✓ {file_info.full_path.name} → {output_path.name} ({input_size_str} → {output_size_str})"
                })

                # Log to file if enabled
                if self.config.get("logging", "enable_file_logging", True):
                    self._log_to_file(f"SUCCESS: {file_info.full_path} → {output_path} ({input_size_str} → {output_size_str})")
            else:
                failure_count += 1
                self.progress_queue.put({
                    "type": "log",
                    "message": f"✗ {file_info.full_path.name} → Error: {result.error_msg}"
                })

                # Log to file if enabled
                if self.config.get("logging", "enable_file_logging", True):
                    self._log_to_file(f"FAILED: {file_info.full_path} → {result.error_msg}")

        # Update progress to 100%
        self.progress_queue.put({"type": "progress", "value": 100, "label": ""})

        # Show summary
        summary = f"\nConversion complete: {success_count} succeeded, {failure_count} failed, {skipped_count} skipped"
        self.progress_queue.put({"type": "log", "message": summary})

        if self.config.get("logging", "enable_file_logging", True):
            self._log_to_file(summary)

        # Handle delete originals if enabled
        if self.config.get("output", "delete_originals_after_conversion", False) and success_count > 0:
            self._handle_delete_originals(successful_conversions)

        self.progress_queue.put({"type": "complete"})

    def _handle_overwrite(self, file_info: FileInfo, output_path: Path) -> Optional[bool]:
        """
        Handle overwrite decision for existing file.

        Returns:
            True: Overwrite
            False: Skip
            None: Cancel all
        """
        # Check if user has already made a decision for all files
        if self.overwrite_apply_to_all:
            return self.overwrite_choice == "overwrite"

        # Check if config says to overwrite without asking
        if self.config.get("output", "overwrite_existing", False):
            return True

        # Need to ask user - use queue to signal main thread
        response_queue = queue.Queue()

        def ask_user():
            dialog = OverwriteDialog(self.root, file_info.full_path.name, output_path)
            choice, apply_to_all = dialog.show()
            response_queue.put((choice, apply_to_all))

        # Schedule dialog on main thread
        self.root.after(0, ask_user)

        # Wait for response
        choice, apply_to_all = response_queue.get()

        if apply_to_all:
            self.overwrite_apply_to_all = True
            self.overwrite_choice = choice

        if choice == "cancel":
            return None
        elif choice == "overwrite":
            return True
        else:  # skip
            return False

    def _handle_delete_originals(self, successful_conversions: List[ConversionResult]):
        """Handle deletion of original files after successful conversion."""
        if not successful_conversions:
            return

        # Show scary confirmation dialog
        file_list = "\n".join([f"  • {r.input_file.full_path.name}" for r in successful_conversions[:10]])
        if len(successful_conversions) > 10:
            file_list += f"\n  ... and {len(successful_conversions) - 10} more"

        response_queue = queue.Queue()

        def ask_user():
            response = messagebox.askokcancel(
                "⚠️ PERMANENT DELETION WARNING",
                f"You are about to PERMANENTLY DELETE {len(successful_conversions)} original files.\n\n"
                f"This action CANNOT be undone!\n\n"
                f"Files to be deleted:\n{file_list}\n\n"
                f"Are you absolutely sure?",
                icon="warning"
            )
            response_queue.put(response)

        self.root.after(0, ask_user)
        should_delete = response_queue.get()

        if should_delete:
            deleted_count = 0
            for result in successful_conversions:
                try:
                    result.input_file.full_path.unlink()
                    deleted_count += 1
                    self.progress_queue.put({
                        "type": "log",
                        "message": f"🗑 Deleted: {result.input_file.full_path.name}"
                    })

                    if self.config.get("logging", "enable_file_logging", True):
                        self._log_to_file(f"DELETED: {result.input_file.full_path}")
                except Exception as e:
                    self.progress_queue.put({
                        "type": "log",
                        "message": f"✗ Failed to delete {result.input_file.full_path.name}: {e}"
                    })

            summary = f"\nDeleted {deleted_count} of {len(successful_conversions)} original files"
            self.progress_queue.put({"type": "log", "message": summary})

            if self.config.get("logging", "enable_file_logging", True):
                self._log_to_file(summary)

    def _log_to_file(self, message: str):
        """Log message to file."""
        log_path = Path(self.config.get("logging", "log_file_path", "png2webp.log"))

        try:
            timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            with open(log_path, "a", encoding="utf-8") as f:
                f.write(f"[{timestamp}] {message}\n")
        except Exception as e:
            print(f"Failed to write to log file: {e}")

    def _cancel_conversion(self):
        """Cancel the ongoing conversion."""
        self.cancel_flag.set()
        self._log("Cancellation requested...")

    def _open_output_folder(self):
        """Open the output folder in file explorer."""
        output_dir = self.config.get("paths", "output_directory")

        if not Path(output_dir).exists():
            messagebox.showinfo("Folder Not Found", f"Output folder does not exist yet:\n{output_dir}")
            return

        if sys.platform == "win32":
            subprocess.run(["explorer", output_dir])
        elif sys.platform == "darwin":
            subprocess.run(["open", output_dir])
        else:
            subprocess.run(["xdg-open", output_dir])

    def _open_settings(self):
        """Open settings dialog."""
        dialog = SettingsDialog(self.root, self.config)
        if dialog.show():
            # Reload config values into UI
            self.overwrite_without_asking.set(self.config.get("output", "overwrite_existing", False))
            messagebox.showinfo("Settings Saved", "Settings have been saved successfully.")

    def _poll_queue(self):
        """Poll the progress queue for updates from worker thread."""
        try:
            while True:
                msg = self.progress_queue.get_nowait()

                if msg["type"] == "log":
                    self._log(msg["message"])
                elif msg["type"] == "progress":
                    self.progress_var.set(msg["value"])
                    self.progress_label_var.set(msg.get("label", ""))
                elif msg["type"] == "complete":
                    self.converting = False
                    self.convert_button.configure(state=tk.NORMAL)
                    self.cancel_button.configure(state=tk.DISABLED)
                    self.progress_var.set(0)
                    self.progress_label_var.set("")
        except queue.Empty:
            pass

        # Schedule next poll
        self.root.after(100, self._poll_queue)


# ============================================================================
# MAIN ENTRY POINT
# ============================================================================

def main():
    """Main entry point."""
    # Load configuration
    config = Config()

    # Validate cwebp
    success, message = validate_cwebp(config)
    if not success:
        show_cwebp_error_and_exit(config, message)

    # Create and run application
    root = tk.Tk()
    app = WebPConverterApp(root, config)
    root.mainloop()


if __name__ == "__main__":
    main()
