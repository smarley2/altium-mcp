# Altium MCP — Hermes Review Export Package Branch

This branch is a simplified Altium MCP server focused on one purpose:

Create the review export package for a PCB project from Hermes with the smallest practical MCP tool surface.

Instead of exposing many low-level Altium tools to the agent, this branch keeps the review workflow behind one high-level tool:

- `prepare_hermes_review_package`

A small inspection helper is also kept:

- `get_project_info`

Everything else that was unrelated to the review export package workflow has been removed from the MCP tool surface.

## Why this branch exists

The original Altium MCP server exposed many tools for symbols, PCB layout, screenshots, component queries, output job inspection, rules, and diagnostics. For the Hermes review package workflow, most of those tools are unnecessary and increase prompt/tool-schema size.

This branch reduces the MCP interface to the workflow Hermes actually needs:

1. Discover project variants.
2. Create or update Hermes review OutJob files for each variant.
3. Register those OutJobs in the `.PrjPcb` if needed.
4. Run the review export containers for each variant.
5. Verify generated files.
6. Write per-variant manifests.
7. Return one compact package summary for handoff to review agents.

## Remaining MCP tools

### `prepare_hermes_review_package`

Primary workflow tool.

Hermes tool name when the MCP server is registered as `altium`:

```text
mcp_altium_prepare_hermes_review_package
```

Arguments:

```text
project_path: string = ""
variants: list | null = null
container_names: list | null = null
```

Behavior:

- Resolves the project directory.
- Selects variants from the project, unless `variants` is explicitly provided.
- Creates or updates `Settings/Hermes_Review_Variant-*.OutJob` files.
- Registers missing Hermes review OutJobs inside the project `.PrjPcb`.
- Runs the selected review export containers for each variant.
- Scans `Project_Outputs/Hermes_Review/Variant-*` for generated files.
- Writes a `manifest.json` in each variant output folder.
- Returns a JSON summary containing variants, containers, OutJobs, output files, warnings, response failures, and review handoff hints.

Default containers run by the tool:

```text
BOM
Assembly-Documentation
```

The default list is defined in `server/main.py`:

```python
DEFAULT_REVIEW_CONTAINERS = [
    "BOM",
    "Assembly-Documentation",
]
```

If another container list is needed, pass `container_names` explicitly.

Example Hermes request:

```text
Use mcp_altium_prepare_hermes_review_package for D:\path\to\project
```

Example direct JSON-style call:

```json
{
  "project_path": "D:\\path\\to\\project",
  "variants": null,
  "container_names": null
}
```

### `get_project_info`

Lightweight inspection helper.

Hermes tool name when the MCP server is registered as `altium`:

```text
mcp_altium_get_project_info
```

It returns filesystem-level project information:

- project directory
- `.PrjPcb` file
- discovered variants
- schematic documents
- PCB documents
- OutJob files
- Hermes review OutJob files

This tool is useful before running the package workflow or when troubleshooting project path/variant discovery.

## Tools intentionally removed from the MCP surface

The following tools are not needed as exposed MCP tools for the simplified review export package branch:

- `list_project_variants`
- `create_hermes_review_outjobs`
- `get_hermes_review_outjobs`
- `run_review_exports`
- `get_output_job_containers`
- `run_output_jobs`
- `create_or_update_clearance_rule`
- `get_server_status`
- component query tools
- schematic symbol creation tools
- PCB layout manipulation tools
- screenshot tools
- PCB rule/class/layer tools
- footprint creation tools

Important distinction:

The MCP wrapper tool `run_output_jobs` was removed, but the internal Altium bridge command named `run_output_jobs` is still used by `prepare_hermes_review_package`. The agent no longer calls it directly; the high-level package workflow calls it internally for each variant.

## Output structure

For each selected variant, the workflow writes outputs under:

```text
<Project>/Project_Outputs/Hermes_Review/Variant-<variant>/
```

Each variant folder gets a generated manifest:

```text
<Project>/Project_Outputs/Hermes_Review/Variant-<variant>/manifest.json
```

The manifest summarizes:

- variant name
- output folder
- OutJob path
- containers run
- generated files
- total byte count
- missing or empty files
- raw export response from the Altium bridge

## Workflow block diagram

A Draw.io version of this diagram is included at:

```text
docs/altium-review-export-workflow.drawio
```

```mermaid
flowchart TD
    A[Hermes Agent] --> B[mcp_altium_prepare_hermes_review_package]
    B --> C[Resolve project_path]
    C --> D[Discover or use selected variants]
    D --> E[Create/update Hermes_Review_Variant-*.OutJob]
    E --> F[Register review OutJobs in .PrjPcb]
    F --> G[For each variant]
    G --> H[Run internal Altium bridge command: run_output_jobs]
    H --> I[Containers: BOM + Assembly-Documentation]
    I --> J[Altium Designer / DelphiScript bridge]
    J --> K[Generated files under Project_Outputs/Hermes_Review/Variant-*]
    K --> L[Write per-variant manifest.json]
    L --> M[Return compact JSON package summary]
    M --> N[Review handoff]
```

## High-level implementation flow

The public MCP tool is intentionally thin:

```text
prepare_hermes_review_package
  -> _resolve_review_variants
  -> _create_hermes_review_outjobs
       -> copy existing ICS_Outputs_Variant-*.OutJob template
       -> retarget output folders to Project_Outputs/Hermes_Review/Variant-*
       -> enable known review outputs
       -> register OutJob in .PrjPcb
  -> _run_review_exports_for_variants
       -> altium_bridge.execute_command("run_output_jobs", ...)
  -> _summarize_review_output_folder
       -> write manifest.json
  -> _review_handoff
  -> return JSON summary
```

## Installing for Hermes Agent on Windows

Run these commands in PowerShell on the same Windows machine that has Altium Designer installed:

```powershell
git clone https://github.com/coffeenmusic/altium-mcp.git
cd altium-mcp
powershell -ExecutionPolicy Bypass -File .\install_altium_mcp_for_hermes_windows.ps1
```

The installer:

1. Verifies that `python`, `hermes`, `start_server.py`, `server/main.py`, and the Altium script project are present.
2. Creates `server\.venv` and installs the pinned MCP server dependencies.
3. Registers the MCP server with Hermes as `altium` using `hermes mcp add altium --command python --args <repo>\start_server.py`.
4. Runs `hermes mcp test altium` so install failures are visible immediately.

If Hermes is already running, restart it or run `/reload-mcp` after installation so the MCP tool schemas are rebuilt.

If the tools do not appear in Hermes, run:

```powershell
powershell -ExecutionPolicy Bypass -File .\diagnose_altium_mcp_hermes_windows.ps1
```

Then paste the diagnostic output into Hermes for troubleshooting.

## Configuration

On first launch, the server attempts to locate Altium Designer automatically by searching for directories matching:

```text
C:\Program Files\Altium\AD*
```

It uses the installation with the largest revision number. If Altium cannot be found, the server configuration may need to be updated manually.

The Altium bridge uses DelphiScript through the `Altium_API.PrjScr` script project.

## How the Altium bridge works

The MCP server communicates with Altium Designer through a request/response scripting bridge:

1. The Python MCP server writes a command request to `workspace/request.json`.
2. The server launches or contacts Altium with instructions to run the `Altium_API.PrjScr` script.
3. The DelphiScript bridge processes the command inside Altium.
4. The script writes the result to `workspace/response.json`.
5. The Python server reads the response and returns it to the MCP tool.

In this simplified branch, the public MCP tool does not expose the low-level bridge commands directly. It uses them internally only as part of the package workflow.

## Development notes

Useful verification commands:

```powershell
.\.venv\Scripts\python.exe -m py_compile server\main.py server\tests\test_review_outjobs.py
```

If pytest is installed in the environment:

```powershell
.\.venv\Scripts\python.exe -m pytest server\tests\test_review_outjobs.py -q
```

## Disclaimer

This is a third-party integration and is not made by Altium.

Original project by [coffeenmusic](https://x.com/coffeenmusic).
