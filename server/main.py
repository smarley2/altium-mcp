from mcp.server.fastmcp import FastMCP, Context
import json
import os
import time
import asyncio
import logging
import subprocess
import tkinter as tk
from tkinter import filedialog
from pathlib import Path
from typing import Dict, Any, Optional
import sys
import win32gui
import win32ui
import win32con
import win32api
from PIL import Image
import io
import base64
import glob
import re
import configparser
import shutil

# Configure logging
logging.basicConfig(
    level=logging.DEBUG,  # Change to DEBUG for more detailed logs
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(),  # Output to console
        logging.FileHandler(str(Path(__file__).with_name('altium_mcp.log')))  # Also log to file
    ]
)
logger = logging.getLogger("AltiumMCPServer")

# Set MCP_DIR to the directory of the current Python file
MCP_DIR = Path(__file__).parent
CONFIG_FILE = MCP_DIR / "config.json"
DEFAULT_SCRIPT_PATH = MCP_DIR / "AltiumScript" / "Altium_API.PrjScr"

# Use a fixed exchange directory for request/response JSON files.
# Both the Python MCP server and the Altium DelphiScript need to independently
# resolve to the same directory. C:\Users\Public is writable by all users and
# exists on every Windows machine. This avoids fragile script-project-path
# resolution that breaks when Altium caches stale script projects.
EXCHANGE_DIR = Path("C:/Users/Public/altium_mcp")
EXCHANGE_DIR.mkdir(exist_ok=True)
REQUEST_FILE = EXCHANGE_DIR / "request.json"
RESPONSE_FILE = EXCHANGE_DIR / "response.json"

# Initialize FastMCP server
mcp = FastMCP("AltiumMCP", description="Altium integration through the Model Context Protocol")

class AltiumConfig:
    def __init__(self):
        self.altium_exe_path = ""
        self.script_path = str(DEFAULT_SCRIPT_PATH)
        self.load_config()
    
    def load_config(self):
        """Load configuration from file or create default if it doesn't exist"""
        if CONFIG_FILE.exists():
            try:
                with open(CONFIG_FILE, "r") as f:
                    config = json.load(f)
                    self.altium_exe_path = config.get("altium_exe_path", "")
                    self.script_path = config.get("script_path", str(DEFAULT_SCRIPT_PATH))
                logger.info(f"Loaded configuration from {CONFIG_FILE}")
            except Exception as e:
                logger.error(f"Error loading configuration: {e}")
                self._create_default_config()
        else:
            logger.info("No configuration file found, creating default")
            self._create_default_config()
    
    def _create_default_config(self):
        """Create a default configuration file with improved Altium executable discovery"""
        
        # Try to find Altium directories dynamically
        altium_base_path = r"C:\Program Files\Altium"
        altium_exe_path = None
        
        if os.path.exists(altium_base_path):
            # Find all directories that match the pattern AD*
            ad_dirs = glob.glob(os.path.join(altium_base_path, "AD*"))
            
            if ad_dirs:
                # Sort directories by version number (extract the number after "AD")
                def get_version_number(dir_path):
                    match = re.search(r"AD(\d+)", os.path.basename(dir_path))
                    if match:
                        return int(match.group(1))
                    return 0
                
                # Sort directories by version number (highest first)
                ad_dirs.sort(key=get_version_number, reverse=True)
                
                # Try each directory until we find one with X2.EXE
                for ad_dir in ad_dirs:
                    potential_exe = os.path.join(ad_dir, "X2.EXE")
                    if os.path.exists(potential_exe):
                        altium_exe_path = potential_exe
                        break
        
        # Set the found path (or empty string if nothing found)
        self.altium_exe_path = altium_exe_path if altium_exe_path else ""
        
        # Save the configuration
        self.save_config()
    
    def save_config(self):
        """Save configuration to file"""
        config = {
            "altium_exe_path": self.altium_exe_path,
            "script_path": self.script_path
        }
        
        try:
            with open(CONFIG_FILE, "w") as f:
                json.dump(config, f, indent=2)
            logger.info(f"Saved configuration to {CONFIG_FILE}")
        except Exception as e:
            logger.error(f"Error saving configuration: {e}")
    
    def verify_paths(self):
        """Verify that the paths in the configuration exist, prompt for input if they don't"""

        # Initialize variables
        root = None
        paths_verified = True
        
        # Check Altium executable
        if not self.altium_exe_path or not os.path.exists(self.altium_exe_path):
            paths_verified = False
            
            # Before prompting, try an automatic discovery
            altium_base_path = r"C:\Program Files\Altium"
            if os.path.exists(altium_base_path):
                logger.info(f"Attempting automatic discovery in {altium_base_path}")
                # Find all directories that match the pattern AD*
                ad_dirs = glob.glob(os.path.join(altium_base_path, "AD*"))
                
                if ad_dirs:
                    # Sort directories by version number (extract the number after "AD")
                    def get_version_number(dir_path):
                        match = re.search(r"AD(\d+)", os.path.basename(dir_path))
                        if match:
                            return int(match.group(1))
                        return 0
                    
                    # Sort directories by version number (highest first)
                    ad_dirs.sort(key=get_version_number, reverse=True)
                    
                    # Try each directory until we find one with X2.EXE
                    for ad_dir in ad_dirs:
                        potential_exe = os.path.join(ad_dir, "X2.EXE")
                        if os.path.exists(potential_exe):
                            self.altium_exe_path = potential_exe
                            logger.info(f"Automatically found Altium at: {self.altium_exe_path}")
                            print(f"Automatically found Altium at: {self.altium_exe_path}")
                            paths_verified = True
                            break
            
            # If automatic discovery failed, prompt for input
            if not self.altium_exe_path or not os.path.exists(self.altium_exe_path):
                if root is None:
                    import tkinter as tk
                    from tkinter import filedialog
                    root = tk.Tk()
                    root.withdraw()  # Hide the main window
                
                logger.info("Altium executable not found. Prompting user for selection...")
                print(f"Altium executable not found. Searched in:")
                print(f"  - Automatically scanned C:\\Program Files\\Altium\\AD*\\X2.EXE")
                print(f"  - Last known path: {self.altium_exe_path}")
                print("Please select the Altium X2.EXE file...")
                
                self.altium_exe_path = filedialog.askopenfilename(
                    title="Select Altium Executable",
                    filetypes=[("Executable files", "*.exe")],  # Only allow .exe files
                    initialdir="C:/Program Files/Altium"
                )
                
                if not self.altium_exe_path:
                    logger.error("No Altium executable selected. Some functionality may not work.")
                    print("Warning: No Altium executable selected. Automatic script execution will be disabled.")
                    paths_verified = False
        
        # Check script path
        if not os.path.exists(self.script_path):
            paths_verified = False
            
            if root is None:
                import tkinter as tk
                from tkinter import filedialog
                root = tk.Tk()
                root.withdraw()  # Hide the main window
            
            logger.info(f"Script file not found at {self.script_path}. Prompting user for selection...")
            print(f"Script file not found at {self.script_path}. Please select the Altium project file...")
            
            selected_path = filedialog.askopenfilename(
                title="Select Altium Project File",
                filetypes=[("Altium Project files", "*.PrjScr")],  # Changed to PrjScr for script project
                initialdir=str(MCP_DIR)
            )
            
            if selected_path:
                self.script_path = selected_path
            else:
                logger.error("No script file selected. Some functionality may not work.")
                print("Warning: No script file selected. Please make sure to create one.")
                paths_verified = False
        
        # Clean up tkinter root if created
        if root is not None:
            root.destroy()
        
        # Save the updated configuration
        self.save_config()
        
        return paths_verified

class AltiumBridge:
    def __init__(self):
        # Ensure the MCP directory exists
        MCP_DIR.mkdir(exist_ok=True)
        
        # Load configuration
        self.config = AltiumConfig()
        self.config.verify_paths()
    
    async def execute_command(self, command: str, params: Dict[str, Any]) -> Dict[str, Any]:
        """Execute a command in Altium via the bridge script"""
        try:
            # Clean up any existing response file
            if RESPONSE_FILE.exists():
                RESPONSE_FILE.unlink()
            
            # Write the request file with command and parameters
            with open(REQUEST_FILE, "w") as f:
                json.dump({
                    "command": command,
                    **params  # Include parameters directly in the main JSON object
                }, f, indent=2)
            
            logger.info(f"Wrote request file for command: {command}")
            
            # Run the Altium script
            success = await self.run_altium_script()
            if not success:
                return {"success": False, "error": "Failed to run Altium script"}
            
            # Wait for the response file
            logger.info(f"Waiting for response file to appear...")
            timeout = 120  # seconds
            start_time = time.time()
            while not RESPONSE_FILE.exists() and time.time() - start_time < timeout:
                await asyncio.sleep(0.5)
            
            if not RESPONSE_FILE.exists():
                logger.error("Timeout waiting for response from Altium")
                return {"success": False, "error": "No response received from Altium (timeout)"}
            
            # Read the response file and print it for debugging
            logger.info("Response file found, reading response")
            response_text = ""
            with open(RESPONSE_FILE, "r") as f:
                response_text = f.read()
            
            # Log the raw response for debugging
            logger.info(f"Raw response (first 200 chars): {response_text[:200]}")
            
            # Parse the JSON response with detailed error handling
            try:
                response = json.loads(response_text)
                logger.info(f"Successfully parsed JSON response")
                return response
            except json.JSONDecodeError as e:
                logger.error(f"Error parsing JSON response: {e}")
                logger.error(f"Error at position {e.pos}, line {e.lineno}, column {e.colno}")
                logger.error(f"Character at error position: '{response_text[e.pos:e.pos+10]}...'")
                
                # Try to manually fix common JSON issues
                logger.info("Attempting to fix JSON response...")
                fixed_text = response_text
                
                # Fix 1: If there's a quoted JSON array, try to fix it
                if '"[' in fixed_text and ']"' in fixed_text:
                    fixed_text = fixed_text.replace('"[', '[').replace(']"', ']')
                    logger.info("Fixed double-quoted JSON array")
                
                # Fix 2: Handle escaped quotes in JSON strings
                fixed_text = fixed_text.replace('\\"', '"')
                
                # Try to parse the fixed JSON
                try:
                    fixed_response = json.loads(fixed_text)
                    logger.info("Successfully parsed fixed JSON response")
                    return fixed_response
                except json.JSONDecodeError as e2:
                    logger.error(f"Still failed to parse JSON after fixes: {e2}")
                
                # If all else fails, return a structured error
                return {
                    "success": False, 
                    "error": f"Invalid JSON response: {e}",
                    "raw_response": response_text[:500]  # Include part of the raw response for diagnosis
                }
        
        except Exception as e:
            logger.error(f"Error executing command: {e}")
            return {"success": False, "error": str(e)}
    
    @staticmethod
    def _resolve_msix_path(virtual_path: str) -> str:
        """Resolve an MSIX-virtualized path to the real filesystem path.

        When Claude Desktop is installed via MSIX (the standard .exe installer
        on modern Windows), file paths are virtualized under AppData\\Roaming\\
        but the real files live at AppData\\Local\\Packages\\Claude_*\\
        LocalCache\\Roaming\\. Child processes of the MSIX app (like Python)
        can see the virtualized paths, but external apps (like Altium) cannot.
        This resolves the path so external processes can find the files.
        """
        appdata = os.environ.get('APPDATA', '')
        if not appdata or not virtual_path.startswith(appdata):
            return virtual_path

        localappdata = os.environ.get('LOCALAPPDATA', '')
        packages_dir = os.path.join(localappdata, 'Packages')
        if not os.path.isdir(packages_dir):
            return virtual_path

        try:
            for item in os.listdir(packages_dir):
                if item.startswith('Claude_'):
                    relative = os.path.relpath(virtual_path, appdata)
                    real_path = os.path.join(packages_dir, item, 'LocalCache', 'Roaming', relative)
                    if os.path.exists(real_path):
                        logger.info(f"Resolved MSIX path: {virtual_path} -> {real_path}")
                        return real_path
        except Exception as e:
            logger.warning(f"Error resolving MSIX path: {e}")

        return virtual_path

    async def run_altium_script(self) -> bool:
        """Run the Altium bridge script"""
        if not os.path.exists(self.config.altium_exe_path):
            logger.error(f"Altium executable not found at: {self.config.altium_exe_path}")
            print(f"Error: Altium executable not found. Please check the configuration.")
            return False

        if not os.path.exists(self.config.script_path):
            logger.error(f"Script file not found at: {self.config.script_path}")
            print(f"Error: Script file not found. Please check the configuration.")
            return False

        try:
            # Resolve MSIX-virtualized path so Altium (an external process
            # outside the MSIX sandbox) can find the script files
            script_path = self._resolve_msix_path(self.config.script_path)

            # Command format: X2.EXE -RScriptingSystem:RunScript(ProjectName="path\file.PrjScr"|ProcName="ModuleName>Run")
            # Use shell=False with an argv list. The original shell=True command escaped
            # the pipe for cmd.exe with ^|, but cmd.exe still treats the parentheses in
            # -RScriptingSystem:RunScript(...) specially and can fail with
            # "The syntax of the command is incorrect." Launching X2.EXE directly avoids
            # cmd.exe parsing entirely, so the pipe and > in ProcName are passed literally
            # The current configured script path has no spaces, so omit nested
            # ProjectName/ProcName quotes. This avoids Altium 21 ignoring the
            # command-line script request after CreateProcess receives literal
            # quote characters inside the -R argument. Altium 21 docs show
            # ProcName as the script unit filename plus procedure name
            # (e.g. HelloWorld.pas>HelloWorld).
            script_arg = f'-RScriptingSystem:RunScript(ProjectName={script_path}|ProcName=Altium_API.pas>Run)'
            command = [self.config.altium_exe_path, script_arg]

            logger.info(f"Running command: {command}")

            # Start the process
            process = subprocess.Popen(command, shell=False)

            # Don't wait for completion - Altium will run the script and generate the response
            logger.info(f"Launched Altium with script, process ID: {process.pid}")
            return True
        
        except Exception as e:
            logger.error(f"Error launching Altium: {e}")
            return False

# Create a global bridge instance
altium_bridge = AltiumBridge()


def _normalize_project_dir(project_path: str = "") -> Path:
    """Resolve a project file/directory to an Altium project directory.

    Raises FileNotFoundError if project_path is empty — callers must provide it.
    """
    if not project_path:
        raise FileNotFoundError(
            "project_path is required; no default directory is configured"
        )
    path = Path(project_path)
    if path.suffix.lower() == ".prjpcb":
        return path.parent
    return path


def _find_project_file(project_dir: Path) -> Optional[Path]:
    prj_files = sorted(project_dir.glob("*.PrjPcb"))
    return prj_files[0] if prj_files else None


def _discover_variants(project_dir: Path) -> list[str]:
    variants = set()
    settings_dir = project_dir / "Settings"
    for outjob in settings_dir.glob("*Variant-*.OutJob"):
        match = re.search(r"Variant-([A-Za-z0-9_-]+)\.OutJob$", outjob.name, re.IGNORECASE)
        if match:
            variants.add(match.group(1))
    # Do not regex-scan the binary .PrjPcbVariants file for arbitrary two-digit
    # strings: that produced many false positives in Altium 21 projects. The
    # project's variant OutJob naming is the reliable source for this workflow.
    return sorted(variants)


DEFAULT_REVIEW_CONTAINERS = [
    "BOM",
    "Assembly-Documentation",
]

def _backup_file(path: Path) -> Optional[Path]:
    """Create a timestamped side-by-side backup if the file exists."""
    if not path.exists():
        return None
    timestamp = time.strftime("%Y%m%d_%H%M%S")
    backup = path.with_name(f"{path.name}.bak_{timestamp}")
    suffix = 1
    while backup.exists():
        backup = path.with_name(f"{path.name}.bak_{timestamp}_{suffix}")
        suffix += 1
    shutil.copy2(path, backup)
    return backup


def _normalize_altium_rel_path(path: str) -> str:
    return path.replace("/", "\\").strip().lower()


def _register_outjobs_in_project(project_dir: Path, outjob_paths: list[Path]) -> Dict[str, Any]:
    """Add missing Hermes OutJobs as project documents in the .PrjPcb file.

    The OutJob files are useful on disk, but Altium treats project-registered
    OutJobs more consistently. This edits the text .PrjPcb directly and creates
    a backup before changing it.
    """
    project_file = _find_project_file(project_dir)
    if not project_file:
        return {"project_file": None, "added": [], "already_present": [], "backup": None, "warning": "No .PrjPcb file found"}

    text = project_file.read_text(encoding="latin-1")
    existing_paths = {
        _normalize_altium_rel_path(match.group(1))
        for match in re.finditer(r"(?m)^DocumentPath=(.+)$", text)
    }
    doc_numbers = [int(match.group(1)) for match in re.finditer(r"(?m)^\[Document(\d+)\]$", text)]
    next_doc = max(doc_numbers, default=0) + 1

    added = []
    already_present = []
    sections = []
    for outjob_path in outjob_paths:
        try:
            rel_path = outjob_path.relative_to(project_dir)
        except ValueError:
            rel_path = outjob_path
        altium_path = str(rel_path).replace("/", "\\")
        if _normalize_altium_rel_path(altium_path) in existing_paths:
            already_present.append(altium_path)
            continue
        sections.append(f"\n[Document{next_doc}]\nDocumentPath={altium_path}\n")
        added.append(altium_path)
        existing_paths.add(_normalize_altium_rel_path(altium_path))
        next_doc += 1

    backup = None
    if added:
        backup = _backup_file(project_file)
        project_file.write_text(text.rstrip() + "\n" + "".join(sections), encoding="latin-1")

    return {
        "project_file": str(project_file),
        "added": added,
        "already_present": already_present,
        "backup": str(backup) if backup else None,
    }


def _set_ini_line(text: str, key: str, value: str) -> str:
    pattern = rf"(?m)^{re.escape(key)}=.*$"
    replacement = f"{key}={value}"
    if re.search(pattern, text):
        return re.sub(pattern, replacement, text, count=1)
    return text


def _enable_review_outputs_by_template_indices(text: str) -> str:
    """Enable the known review outputs from the existing project template.

    Keep these indices hard coded for now because the current project template is
    stable and this makes debugging against Altium's OutJob UI straightforward.
    Use get_output_job_containers to inspect index-to-name mapping before
    changing these values.
    """
    hardcoded_enables = {
        "OutputEnabled3": "1",
        "OutputEnabled3_OutputMedium5": "2",
        "OutputEnabled14": "1",
        "OutputEnabled15": "1",
    }
    for key, value in hardcoded_enables.items():
        text = _set_ini_line(text, key, value)
    return text


def _summarize_outjob(outjob_path: Path) -> Dict[str, Any]:
    parser = configparser.ConfigParser(interpolation=None, strict=False)
    parser.optionxform = str
    parser.read(outjob_path, encoding="latin-1")
    group = parser["OutputGroup1"] if parser.has_section("OutputGroup1") else {}
    mediums = []
    i = 1
    while group.get(f"OutputMedium{i}"):
        mediums.append({"index": i, "name": group.get(f"OutputMedium{i}"), "type": group.get(f"OutputMedium{i}_Type")})
        i += 1
    outputs = []
    i = 1
    while group.get(f"OutputType{i}"):
        outputs.append({
            "index": i,
            "type": group.get(f"OutputType{i}"),
            "name": group.get(f"OutputName{i}"),
            "category": group.get(f"OutputCategory{i}"),
            "variant": group.get(f"OutputVariantName{i}", ""),
            "enabled": group.get(f"OutputEnabled{i}", "0"),
            "output_document_path": group.get(f"OutputDocumentPath{i}", ""),
            "medium_slots": {m["name"]: group.get(f"OutputEnabled{i}_OutputMedium{m['index']}", "0") for m in mediums},
        })
        i += 1
    hermes_section = dict(parser["HermesReview"]) if parser.has_section("HermesReview") else {}
    return {
        "path": str(outjob_path),
        "name": group.get("Name", outjob_path.name),
        "target_output_medium": group.get("TargetOutputMedium", ""),
        "variant_name": group.get("VariantName", ""),
        "mediums": mediums,
        "outputs": outputs,
        "hermes_review": hermes_section,
    }


def _create_hermes_review_outjobs(project_path: str = "", variants: Optional[list[str]] = None) -> Dict[str, Any]:
    project_dir = _normalize_project_dir(project_path)
    if not project_dir.exists():
        raise FileNotFoundError(f"Project directory does not exist: {project_dir}")
    settings_dir = project_dir / "Settings"
    output_root = project_dir / "Project_Outputs" / "Hermes_Review"
    pcb_docs = sorted((project_dir / "Layout").glob("*.PcbDoc"))
    pcb_doc = pcb_docs[0] if pcb_docs else None
    variants = variants or _discover_variants(project_dir)
    created = []
    for variant in variants:
        src = settings_dir / f"ICS_Outputs_Variant-{variant}.OutJob"
        if not src.exists():
            src = settings_dir / f"Hermes_Review_Variant-{variant}.OutJob"
        if not src.exists():
            raise FileNotFoundError(f"No source OutJob found for variant {variant}: {src}")
        dst = settings_dir / f"Hermes_Review_Variant-{variant}.OutJob"
        text = src.read_text(encoding="latin-1")
        text = re.sub(r"(?m)^Name=.*$", f"Name=Hermes_Review_Variant-{variant}.OutJob", text, count=1)
        text = re.sub(r"(?m)^TargetOutputMedium=.*$", "TargetOutputMedium=Design-Checks-Documentation", text, count=1)
        if pcb_doc:
            pcb_path = str(pcb_doc).replace("/", "\\")
            text = re.sub(r"DocumentPath=[^|\r\n]*?\.PcbDoc", lambda m: "DocumentPath=" + pcb_path, text)
        text = _enable_review_outputs_by_template_indices(text)
        rel_root = f"Project_Outputs\\Hermes_Review\\Variant-{variant}\\"
        abs_root = str((output_root / f"Variant-{variant}")).replace("/", "\\") + "\\"
        text = re.sub(r"(?m)^OutputBasePath\d+=.*$", lambda m: m.group(0).split("=")[0] + "=" + rel_root, text)
        text = re.sub(r"(?m)^OutputFilePath\d+=.*$", lambda m: m.group(0).split("=")[0] + "=" + abs_root, text)
        text = re.sub(r"(?m)^RelativeOutputPath\d+=.*$", lambda m: m.group(0).split("=")[0] + "=" + abs_root, text)
        marker = (
            f"\n[HermesReview]\nManagedBy=Hermes Agent\nSourceOutJob=ICS_Outputs_Variant-{variant}.OutJob\n"
            f"Variant={variant}\nOutputRoot={rel_root}\nPurpose=AI schematic review, variant BOM export, ERC/DRC/report collection\n"
        )
        if "[HermesReview]" not in text:
            text += marker
        backup = _backup_file(dst)
        dst.write_text(text, encoding="latin-1")
        (output_root / f"Variant-{variant}").mkdir(parents=True, exist_ok=True)
        outjob_summary = _summarize_outjob(dst)
        outjob_summary["backup"] = str(backup) if backup else None
        created.append(outjob_summary)
    project_file = _find_project_file(project_dir)
    project_registration = _register_outjobs_in_project(project_dir, [Path(item["path"]) for item in created])
    return {
        "project_dir": str(project_dir),
        "project_file": str(project_file) if project_file else None,
        "variants": variants,
        "review_output_root": str(output_root),
        "outjobs": created,
        "project_registration": project_registration,
    }


@mcp.tool()
async def get_project_info(ctx: Context, project_path: str = "") -> str:
    """Get filesystem-level project info, schematic/PCB documents, variants, and OutJobs."""
    try:
        project_dir = _normalize_project_dir(project_path)
        result = {
            "project_dir": str(project_dir),
            "project_file": str(_find_project_file(project_dir)) if _find_project_file(project_dir) else None,
            "variants": _discover_variants(project_dir),
            "schematic_documents": [str(p) for p in sorted((project_dir / "Schematics").glob("*.SchDoc"))],
            "pcb_documents": [str(p) for p in sorted((project_dir / "Layout").glob("*.PcbDoc"))],
            "outjobs": [str(p) for p in sorted((project_dir / "Settings").glob("*.OutJob"))],
            "hermes_review_outjobs": [str(p) for p in sorted((project_dir / "Settings").glob("Hermes_Review_Variant-*.OutJob"))],
        }
        return json.dumps(result, indent=2)
    except Exception as exc:
        logger.exception("Failed to get project info")
        return json.dumps({"error": str(exc)})


def _resolve_review_variants(project_dir: Path, variants: Optional[list[str]] = None) -> list[str]:
    selected = variants or _discover_variants(project_dir)
    return [str(v) for v in selected if str(v).strip() and str(v).strip() != "[No Variations]"]


def _summarize_review_output_folder(
    project_dir: Path,
    variant: str,
    container_names: list[str],
    outjob_path: Path,
    export_response: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    output_folder = project_dir / "Project_Outputs" / "Hermes_Review" / f"Variant-{variant}"
    output_folder.mkdir(parents=True, exist_ok=True)

    files = []
    total_bytes = 0
    missing_or_empty = []
    for path in sorted(p for p in output_folder.rglob("*") if p.is_file()):
        if path.name == "manifest.json":
            continue
        size = path.stat().st_size
        rel_path = str(path.relative_to(output_folder))
        total_bytes += size
        files.append({"path": str(path), "relative_path": rel_path, "bytes": size})
        if size <= 0:
            missing_or_empty.append(str(path))

    summary = {
        "variant": variant,
        "folder": str(output_folder),
        "outjob_path": str(outjob_path),
        "containers": container_names,
        "file_count": len(files),
        "total_bytes": total_bytes,
        "missing_or_empty": missing_or_empty,
        "files": files,
        "export_response": export_response,
    }
    manifest_path = output_folder / "manifest.json"
    manifest_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    summary["manifest"] = str(manifest_path)
    return summary


def _review_handoff(outputs: list[Dict[str, Any]]) -> Dict[str, Any]:
    handoff = {}
    for output in outputs:
        handoff[f"Variant-{output['variant']}"] = ["electronic-schematic-review"]
        if any("bom" in item["relative_path"].lower() for item in output.get("files", [])):
            handoff[f"Variant-{output['variant']} BOM files"] = ["windchill-bom-review"]
    return handoff


async def _run_review_exports_for_variants(
    project_dir: Path,
    variants: list[str],
    container_names: list[str],
) -> Dict[str, Any]:
    results = []
    outputs = []
    warnings = []
    for variant in variants:
        outjob_path = project_dir / "Settings" / f"Hermes_Review_Variant-{variant}.OutJob"
        if not outjob_path.exists():
            _create_hermes_review_outjobs(str(project_dir), [variant])
        response = await altium_bridge.execute_command(
            "run_output_jobs",
            {"container_names": container_names, "outjob_path": str(outjob_path)},
        )
        results.append({"variant": variant, "outjob_path": str(outjob_path), "response": response})
        output_summary = _summarize_review_output_folder(
            project_dir,
            variant,
            container_names,
            outjob_path,
            response if isinstance(response, dict) else {"raw_response": response},
        )
        outputs.append(output_summary)
        if not output_summary["file_count"]:
            warnings.append(
                f"Variant {variant}: no generated files found under {output_summary['folder']} after export command"
            )
        if output_summary["missing_or_empty"]:
            warnings.append(
                f"Variant {variant}: {len(output_summary['missing_or_empty'])} generated files are empty"
            )
    return {"results": results, "outputs": outputs, "warnings": warnings}


@mcp.tool()
async def prepare_hermes_review_package(ctx: Context, project_path: str = "", variants: list = None, container_names: list = None) -> str:
    """Create/update Hermes review OutJobs, run review exports, verify generated files, and write per-variant manifests.

    This is the preferred high-level workflow for Hermes because it returns one compact
    package summary instead of requiring multiple agent/tool exchanges.
    """
    try:
        project_dir = _normalize_project_dir(project_path)
        if not project_dir.exists():
            raise FileNotFoundError(f"Project directory does not exist: {project_dir}")

        selected_variants = _resolve_review_variants(project_dir, variants or None)
        selected_containers = container_names or DEFAULT_REVIEW_CONTAINERS
        outjob_result = _create_hermes_review_outjobs(str(project_dir), selected_variants)
        run_result = await _run_review_exports_for_variants(project_dir, selected_variants, selected_containers)

        warnings = list(run_result["warnings"])
        if not selected_variants:
            warnings.append("No real variants were selected or discovered")

        response_failures = []
        for result in run_result["results"]:
            response = result.get("response")
            if isinstance(response, dict) and response.get("success") is False:
                response_failures.append({
                    "variant": result.get("variant"),
                    "error": response.get("error", "MCP export command returned success=false"),
                })

        success = bool(selected_variants) and not warnings and not response_failures
        return json.dumps({
            "success": success,
            "project_dir": str(project_dir),
            "project_file": str(_find_project_file(project_dir)) if _find_project_file(project_dir) else None,
            "variants": selected_variants,
            "containers": selected_containers,
            "outjobs": [item.get("path") for item in outjob_result.get("outjobs", [])],
            "project_registration": outjob_result.get("project_registration"),
            "outputs": run_result["outputs"],
            "handoff": _review_handoff(run_result["outputs"]),
            "export_results": run_result["results"],
            "warnings": warnings,
            "response_failures": response_failures,
        }, indent=2)
    except Exception as exc:
        logger.exception("Failed to prepare Hermes review package")
        return json.dumps({"success": False, "error": str(exc)})


if __name__ == "__main__":
    logger.info("Starting Altium MCP Server...")
    logger.info(f"Using MCP directory: {MCP_DIR}")
    
    # Initialize the directory
    MCP_DIR.mkdir(exist_ok=True)
    
    # Create the AltiumScript directory if it doesn't exist
    script_dir = MCP_DIR / "AltiumScript"
    script_dir.mkdir(exist_ok=True)
    
    # Verify configuration before starting
    if not altium_bridge.config.verify_paths():
        print("Warning: Configuration not complete. Some functionality may not work.")
    
    # Print status
    print(f"Altium executable: {altium_bridge.config.altium_exe_path}")
    print(f"Script path: {altium_bridge.config.script_path}")
    
    # Run the server
    mcp.run(transport='stdio')