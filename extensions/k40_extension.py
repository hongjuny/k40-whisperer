#!/usr/bin/env python3
"""
K40 Whisperer Inkscape Extension
Renders selected objects to 1000 DPI PNG and sends to K40 Whisperer for laser control.
"""

import sys
import os
import tempfile
import subprocess

# Add inkex to path (Inkscape's extension library)
sys.path.append('/usr/share/inkscape/extensions')
sys.path.append('/Applications/Inkscape.app/Contents/Resources/share/inkscape/extensions')

try:
    import inkex
except ImportError:
    print("Error: inkex module not found. Make sure this is run from Inkscape.", file=sys.stderr)
    sys.exit(1)


class K40WhispererExtension(inkex.EffectExtension):
    """Inkscape extension to send designs to K40 Whisperer laser controller."""
    
    def effect(self):
        """Main entry point called by Inkscape."""
        
        # Check if anything is selected
        if not self.svg.selected:
            inkex.errormsg("Please select at least one object to send to K40 Whisperer.")
            return
        
        try:
            # Render selected objects to PNG
            png_path = self.render_selection_to_png()
            
            # Launch K40 Whisperer with the rendered image
            self.launch_k40_whisperer(png_path)
            
        except Exception as e:
            inkex.errormsg(f"Error: {str(e)}")
            raise
    
    def render_selection_to_png(self):
        """Render selected objects to 1000 DPI PNG using Inkscape CLI."""
        
        # Create temp directory
        temp_dir = tempfile.mkdtemp(prefix="k40_inkscape_")
        svg_temp = os.path.join(temp_dir, "selection.svg")
        png_temp = os.path.join(temp_dir, "render.png")
        
        # Save current document to temp SVG
        # Use document.write() instead of self.save()
        with open(svg_temp, 'wb') as f:
            self.document.write(f)
        
        # Get IDs of selected objects
        selected_ids = [elem.get_id() for elem in self.svg.selected.values()]
        
        # Find Inkscape executable
        inkscape_exe = self.find_inkscape()
        
        # Build command for Inkscape 1.x+
        # Export selected objects at 1000 DPI
        cmd = [
            inkscape_exe,
            svg_temp,
            f"--export-id={selected_ids[0]}",  # Primary selection
            "--export-area-drawing",            # Tight crop to content
            "--export-dpi=1000",                # High resolution
            f"--export-filename={png_temp}"
        ]
        
        # If multiple objects selected, add them all
        for obj_id in selected_ids[1:]:
            cmd.append(f"--export-id-only")
            
        # Execute Inkscape
        result = subprocess.run(cmd, capture_output=True, text=True)
        
        if result.returncode != 0:
            raise Exception(f"Inkscape rendering failed: {result.stderr}")
        
        if not os.path.exists(png_temp) or os.path.getsize(png_temp) == 0:
            raise Exception("Rendering produced empty file")
        
        return png_temp
    
    def find_inkscape(self):
        """Find Inkscape executable."""
        # Common Inkscape locations
        locations = [
            "/Applications/Inkscape.app/Contents/MacOS/inkscape",
            "/usr/bin/inkscape",
            "/usr/local/bin/inkscape",
        ]
        
        for path in locations:
            if os.path.exists(path):
                return path
        
        # Try which command
        try:
            result = subprocess.run(["which", "inkscape"], capture_output=True, text=True)
            if result.returncode == 0:
                return result.stdout.strip()
        except:
            pass
        
        raise Exception("Inkscape executable not found")
    
    def launch_k40_whisperer(self, png_path):
        """Launch K40 Whisperer with rendered PNG."""
        
        # Search for k40_whisperer.py in common locations
        possible_locations = [
            # Development location (current working directory)
            os.path.join(os.path.expanduser("~"), "Documents/works/k40-whisperer/k40_whisperer.py"),
            # Same directory as extension
            os.path.join(os.path.dirname(os.path.abspath(__file__)), "k40_whisperer.py"),
            # Parent directory of extensions
            os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "k40_whisperer.py"),
            # Home directory
            os.path.join(os.path.expanduser("~"), "k40_whisperer.py"),
            # Desktop
            os.path.join(os.path.expanduser("~"), "Desktop/k40_whisperer.py"),
        ]
        
        k40_script = None
        for path in possible_locations:
            if os.path.exists(path):
                k40_script = path
                break
        
        if k40_script is None:
            raise Exception(f"K40 Whisperer not found. Searched:\n" + "\n".join(possible_locations))
        
        # Use anaconda Python (user's development environment)
        # Try to find conda python
        conda_python_paths = [
            os.path.join(os.path.expanduser("~"), "anaconda3/bin/python"),
            os.path.join(os.path.expanduser("~"), "miniconda3/bin/python"),
            "/opt/anaconda3/bin/python",
            "/usr/local/anaconda3/bin/python",
        ]
        
        python_executable = "python3"  # fallback
        for conda_path in conda_python_paths:
            if os.path.exists(conda_path):
                python_executable = conda_path
                break
        
        # Launch K40 Whisperer with image argument
        cmd = [python_executable, k40_script, "--load-image", png_path]
        
        # Create log file for debugging
        log_file = os.path.join(tempfile.gettempdir(), "k40_extension_debug.log")
        with open(log_file, 'w') as log:
            log.write(f"Python: {python_executable}\n")
            log.write(f"Script: {k40_script}\n")
            log.write(f"Image: {png_path}\n")
            log.write(f"Command: {' '.join(cmd)}\n\n")
        
        # Launch in background, log output
        with open(log_file, 'a') as log:
            subprocess.Popen(cmd, stdout=log, stderr=log)
        
        inkex.utils.debug(f"Launched K40 Whisperer. Check log: {log_file}")


if __name__ == '__main__':
    K40WhispererExtension().run()
