import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import main


def _write_minimal_project(project_dir: Path) -> Path:
    (project_dir / "Settings").mkdir(parents=True)
    (project_dir / "Layout").mkdir()
    (project_dir / "Layout" / "Board.PcbDoc").write_text("pcb", encoding="latin-1")
    project_file = project_dir / "Demo.PrjPcb"
    project_file.write_text(
        "[Design]\n"
        "Version=1.0\n"
        "\n"
        "[Preferences]\n"
        "PrefsVaultGUID=\n"
        "\n"
        "[Document1]\n"
        "DocumentPath=Schematics\\Top.SchDoc\n"
        "AnnotationEnabled=1\n"
        "AnnotateStartValue=1\n"
        "AnnotationIndexControlEnabled=0\n"
        "AnnotateSuffix=\n"
        "AnnotateScope=All\n"
        "AnnotateOrder=-1\n"
        "DoLibraryUpdate=1\n"
        "DoDatabaseUpdate=1\n"
        "ClassGenCCAutoEnabled=1\n"
        "ClassGenCCAutoRoomEnabled=1\n"
        "ClassGenNCAutoScope=None\n"
        "DItemRevisionGUID=\n"
        "GenerateClassCluster=0\n"
        "DocumentUniqueId=\n"
        "\n"
        "[ProjectVariant1]\n"
        "Description=01\n",
        encoding="latin-1",
    )
    return project_file


def _write_minimal_source_outjob(project_dir: Path) -> None:
    (project_dir / "Settings" / "ICS_Outputs_Variant-01.OutJob").write_text(
        "[OutputGroup1]\n"
        "Name=ICS_Outputs_Variant-01.OutJob\n"
        "TargetOutputMedium=BOM\n"
        "VariantName=[No Variations]\n"
        "VariantScope=0\n"
        "OutputMedium1=BOM\n"
        "OutputMedium1_Type=GeneratedFiles\n"
        "OutputType1=BOM_PartType\n"
        "OutputName1=BOM_Windchill\n"
        "OutputCategory1=Report\n"
        "OutputDocumentPath1=\n"
        "OutputVariantName1=01\n"
        "OutputEnabled1=1\n"
        "OutputEnabled1_OutputMedium1=1\n"
        "\n"
        "[PublishSettings]\n"
        "OutputFilePath1=Project_Outputs\\\n"
        "OutputBasePath1=Project_Outputs\\\n"
        "ReleaseManaged1=0\n"
        "\n"
        "[GeneratedFilesSettings]\n"
        "RelativeOutputPath1=Project_Outputs\\\n",
        encoding="latin-1",
    )


def test_create_hermes_review_outjobs_registers_outjob_inside_project(tmp_path):
    project_file = _write_minimal_project(tmp_path)
    _write_minimal_source_outjob(tmp_path)

    result = main._create_hermes_review_outjobs(str(tmp_path), ["01"])

    project_text = project_file.read_text(encoding="latin-1")
    assert "DocumentPath=Settings\\Hermes_Review_Variant-01.OutJob" in project_text
    assert "[Document2]" in project_text
    assert project_text.index("[Document1]") < project_text.index("[Document2]")
    assert "[Preferences]" in project_text
    assert result["project_registration"]["added"] == ["Settings\\Hermes_Review_Variant-01.OutJob"]
    assert result["project_registration"]["already_present"] == []


def test_create_hermes_review_outjobs_does_not_duplicate_existing_project_document(tmp_path):
    project_file = _write_minimal_project(tmp_path)
    _write_minimal_source_outjob(tmp_path)
    project_file.write_text(
        project_file.read_text(encoding="latin-1")
        + "\n[Document2]\nDocumentPath=Settings\\Hermes_Review_Variant-01.OutJob\n",
        encoding="latin-1",
    )

    result = main._create_hermes_review_outjobs(str(tmp_path), ["01"])

    project_text = project_file.read_text(encoding="latin-1")
    assert project_text.count("DocumentPath=Settings\\Hermes_Review_Variant-01.OutJob") == 1
    assert result["project_registration"]["added"] == []
    assert result["project_registration"]["already_present"] == ["Settings\\Hermes_Review_Variant-01.OutJob"]


def test_create_hermes_review_outjobs_backs_up_existing_review_outjob(tmp_path):
    _write_minimal_project(tmp_path)
    _write_minimal_source_outjob(tmp_path)
    existing = tmp_path / "Settings" / "Hermes_Review_Variant-01.OutJob"
    existing.write_text("existing review outjob", encoding="latin-1")

    main._create_hermes_review_outjobs(str(tmp_path), ["01"])

    backups = list((tmp_path / "Settings").glob("Hermes_Review_Variant-01.OutJob.bak_*"))
    assert len(backups) == 1
    assert backups[0].read_text(encoding="latin-1") == "existing review outjob"


def test_prepare_hermes_review_package_uses_run_output_jobs_and_warns_when_no_files(tmp_path, monkeypatch):
    _write_minimal_project(tmp_path)
    _write_minimal_source_outjob(tmp_path)

    calls = []

    class FakeBridge:
        async def execute_command(self, command, params):
            calls.append((command, params))
            return {
                "success": True,
                "result": {
                    "success": True,
                    "total_containers": 1,
                    "successful_containers": 1,
                    "container_results": [
                        {"container_name": "BOM", "success": True, "relative_path": "Project_Outputs\\Hermes_Review\\Variant-01\\"}
                    ],
                },
            }

    monkeypatch.setattr(main, "altium_bridge", FakeBridge())

    raw = asyncio.run(main.prepare_hermes_review_package(None, str(tmp_path), variants=["01"], container_names=["BOM"]))

    assert calls == [
        (
            "run_output_jobs",
            {
                "container_names": ["BOM"],
                "outjob_path": str(tmp_path / "Settings" / "Hermes_Review_Variant-01.OutJob"),
            },
        )
    ]
    result = main.json.loads(raw)
    assert result["success"] is False
    assert result["export_results"][0]["response"]["success"] is True
    assert any("no generated files found" in warning for warning in result["warnings"])


def test_prepare_hermes_review_package_default_containers_exclude_design_checks(tmp_path, monkeypatch):
    _write_minimal_project(tmp_path)
    _write_minimal_source_outjob(tmp_path)

    calls = []

    class FakeBridge:
        async def execute_command(self, command, params):
            calls.append((command, params))
            output_dir = tmp_path / "Project_Outputs" / "Hermes_Review" / "Variant-01"
            output_dir.mkdir(parents=True, exist_ok=True)
            (output_dir / "dummy-output.txt").write_text("generated", encoding="latin-1")
            return {
                "success": True,
                "result": {
                    "success": True,
                    "total_containers": len(params["container_names"]),
                    "successful_containers": len(params["container_names"]),
                    "container_results": [
                        {"container_name": name, "success": True, "relative_path": "Project_Outputs\\Hermes_Review\\Variant-01\\"}
                        for name in params["container_names"]
                    ],
                },
            }

    monkeypatch.setattr(main, "altium_bridge", FakeBridge())

    raw = asyncio.run(main.prepare_hermes_review_package(None, str(tmp_path), variants=["01"]))

    assert calls[0][0] == "run_output_jobs"
    assert calls[0][1]["container_names"] == ["BOM", "Assembly-Documentation"]
    assert "Design-Checks-Documentation" not in calls[0][1]["container_names"]
    result = main.json.loads(raw)
    assert result["containers"] == ["BOM", "Assembly-Documentation"]
    assert result["success"] is True
