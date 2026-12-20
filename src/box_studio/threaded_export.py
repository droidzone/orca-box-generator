"""Export and export-integrity checks for the Threaded Container Designer.

Print layouts reuse :func:`exporters.write_orca_3mf` (one object per part, laid
out on the bed).  The positioned assembly is a single 3MF object made of two
named parts at their mated pose, so OrcaSlicer keeps them as separate volumes
instead of merging the mating surfaces into one shell.
"""

from __future__ import annotations

import datetime as _dt
import json
import struct
import uuid
import zipfile
from pathlib import Path
from typing import Any
from xml.etree import ElementTree as _ET
from xml.sax.saxutils import escape as _xml_escape

import numpy as np

from .exporters import _CONTENT_TYPES_XML, _RELS_XML, _build_project_settings_dict, _resolve_bed_dimensions
from .mesh_generator import MeshData, topology_report

_CORE_NS = "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"


def _mesh_xml(vertices: np.ndarray, triangles: np.ndarray) -> str:
    vertex_lines = "\n".join(
        f'     <vertex x="{x:.9g}" y="{y:.9g}" z="{z:.9g}"/>' for x, y, z in vertices.tolist()
    )
    triangle_lines = "\n".join(
        f'     <triangle v1="{a}" v2="{b}" v3="{c}"/>' for a, b, c in triangles.tolist()
    )
    return (
        "   <mesh>\n    <vertices>\n" + vertex_lines + "\n    </vertices>\n"
        "    <triangles>\n" + triangle_lines + "\n    </triangles>\n   </mesh>\n"
    )


def write_tc_assembly_3mf(path: str | Path, items: list[tuple[str, MeshData]],
                          params: dict[str, Any], host_config: dict[str, Any] | None = None) -> Path:
    """One object, one named part per component, at the canonical mated pose."""
    if not items:
        raise ValueError("Nothing to export.")
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    bed_x, bed_y = _resolve_bed_dimensions(host_config)
    all_v = np.concatenate([m.vertices for _, m in items]).astype(float)
    lo, hi = all_v.min(axis=0), all_v.max(axis=0)
    if hi[0] - lo[0] > bed_x or hi[1] - lo[1] > bed_y:
        raise ValueError("Parts do not fit the selected bed; export fewer parts or reduce dimensions.")
    tx = bed_x / 2 - (lo[0] + hi[0]) / 2
    ty = bed_y / 2 - (lo[1] + hi[1]) / 2
    tz = -lo[2]
    title = str(params.get("name") or "Threaded container")
    esc_title = _xml_escape(title, {'"': "&quot;"})
    seed = uuid.UUID("6ba7b810-9dad-11d1-80b4-00c04fd430c8")
    assembly_id = len(items) + 1
    objects, components, parts = [], [], []
    for index, (name, mesh) in enumerate(items, start=1):
        esc = _xml_escape(name, {'"': "&quot;"})
        objects.append(
            f'  <object id="{index}" p:UUID="{uuid.uuid5(seed, f"tc-part-{index}-{name}")}" name="{esc}" type="model">\n'
            + _mesh_xml(np.asarray(mesh.vertices, dtype=float), np.asarray(mesh.triangles))
            + "  </object>"
        )
        components.append(
            f'    <component objectid="{index}" p:UUID="{uuid.uuid5(seed, f"tc-comp-{index}-{name}")}" '
            'transform="1 0 0 0 1 0 0 0 1 0 0 0"/>'
        )
        parts.append(
            f'    <part id="{index}" subtype="normal_part">\n'
            f'      <metadata key="name" value="{esc}"/>\n'
            '      <metadata key="matrix" value="1 0 0 0 0 1 0 0 0 0 1 0 0 0 0 1"/>\n'
            '      <mesh_stat edges_fixed="0" degenerate_facets="0" facets_removed="0" facets_reversed="0" backwards_edges="0"/>\n'
            "    </part>"
        )
    transform = f"1 0 0 0 1 0 0 0 1 {tx:.4f} {ty:.4f} {tz:.4f}"
    objects.append(
        f'  <object id="{assembly_id}" p:UUID="{uuid.uuid5(seed, "tc-assembly-" + title)}" name="{esc_title}" type="model">\n'
        "   <components>\n" + "\n".join(components) + "\n   </components>\n  </object>"
    )
    model = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        f'<model unit="millimeter" xml:lang="en-US" xmlns="{_CORE_NS}" '
        'xmlns:BambuStudio="http://schemas.bambulab.com/package/2021" '
        'xmlns:p="http://schemas.microsoft.com/3dmanufacturing/production/2015/06" '
        'requiredextensions="p">\n'
        ' <metadata name="Application">OrcaSlicer-2.5.1</metadata>\n'
        ' <metadata name="BambuStudio:3mfVersion">1</metadata>\n'
        f' <metadata name="Title">{esc_title}</metadata>\n'
        f' <metadata name="CreationDate">{_dt.date.today().isoformat()}</metadata>\n'
        " <resources>\n" + "\n".join(objects) + "\n </resources>\n"
        f' <build p:UUID="{uuid.uuid5(seed, "tc-build-" + title)}">\n'
        f'  <item objectid="{assembly_id}" p:UUID="{uuid.uuid5(seed, "tc-item-" + title)}" transform="{transform}" printable="1"/>\n'
        " </build>\n</model>\n"
    )
    settings = (
        '<?xml version="1.0" encoding="UTF-8"?>\n<config>\n'
        f'  <object id="{assembly_id}">\n'
        f'    <metadata key="name" value="{esc_title}"/>\n'
        '    <metadata key="extruder" value="1"/>\n'
        + "\n".join(parts)
        + "\n  </object>\n  <plate>\n"
        '    <metadata key="plater_id" value="1"/>\n'
        '    <metadata key="plater_name" value=""/>\n'
        '    <metadata key="locked" value="false"/>\n'
        "    <model_instance>\n"
        f'      <metadata key="object_id" value="{assembly_id}"/>\n'
        '      <metadata key="instance_id" value="0"/>\n'
        f'      <metadata key="identify_id" value="{100 + assembly_id}"/>\n'
        "    </model_instance>\n  </plate>\n"
        f'  <assemble>\n    <assemble_item object_id="{assembly_id}" instance_id="0" transform="{transform}" offset="0 0 0"/>\n  </assemble>\n'
        "</config>\n"
    )
    project = _build_project_settings_dict({"name": title, "quality": params.get("quality", "standard")}, host_config)
    with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        zf.writestr("[Content_Types].xml", _CONTENT_TYPES_XML)
        zf.writestr("_rels/.rels", _RELS_XML)
        zf.writestr("3D/3dmodel.model", model)
        zf.writestr("Metadata/model_settings.config", settings)
        zf.writestr("Metadata/project_settings.config", json.dumps(project, indent=2, ensure_ascii=False))
    return out


# ---------------------------------------------------------------------------
# Export integrity: read files back and check every shell
# ---------------------------------------------------------------------------
def _welded_report(vertices: np.ndarray, triangles: np.ndarray) -> dict[str, Any]:
    unique, inverse = np.unique(np.asarray(vertices, dtype=np.float32), axis=0, return_inverse=True)
    tri = inverse.reshape(-1)[np.asarray(triangles)].astype(np.int64)
    pts = unique[tri].astype(float)
    volume = float(np.sum(pts[:, 0] * np.cross(pts[:, 1], pts[:, 2])) / 6 / 1000)
    mesh = MeshData(unique, tri.astype(np.int32), np.zeros((len(tri), 3), np.float32), {}, volume)
    report = topology_report(mesh)
    report["volume_cm3"] = volume
    return report


def read_binary_stl(path: str | Path) -> tuple[np.ndarray, np.ndarray]:
    data = Path(path).read_bytes()
    if len(data) < 84:
        raise ValueError("STL file is truncated.")
    count = struct.unpack("<I", data[80:84])[0]
    if len(data) != 84 + 50 * count:
        raise ValueError("STL file size does not match its triangle count.")
    rec = np.frombuffer(data, dtype=np.dtype([("n", "<f4", (3,)), ("v", "<f4", (3, 3)), ("a", "<u2")]), offset=84)
    vertices = rec["v"].reshape(-1, 3)
    return vertices, np.arange(len(vertices)).reshape(-1, 3)


def read_3mf_objects(path: str | Path) -> list[dict[str, Any]]:
    """Mesh objects (with names) and the component structure of a 3MF file."""
    with zipfile.ZipFile(path) as zf:
        root = _ET.fromstring(zf.read("3D/3dmodel.model"))
        settings = zf.read("Metadata/model_settings.config").decode("utf-8") if "Metadata/model_settings.config" in zf.namelist() else ""
    ns = {"m": _CORE_NS}
    out = []
    for obj in root.findall("m:resources/m:object", ns):
        mesh = obj.find("m:mesh", ns)
        entry = {"id": obj.get("id"), "name": obj.get("name"), "components": []}
        if mesh is not None:
            v = np.array([[float(e.get(k)) for k in "xyz"] for e in mesh.find("m:vertices", ns)], dtype=np.float32)
            t = np.array([[int(e.get(k)) for k in ("v1", "v2", "v3")] for e in mesh.find("m:triangles", ns)], dtype=np.int64)
            entry.update(vertices=v, triangles=t)
        comps = obj.find("m:components", ns)
        if comps is not None:
            entry["components"] = [c.get("objectid") for c in comps]
        out.append(entry)
    for entry in out:
        entry["settings"] = settings
    return out


def verify_tc_export(paths: list[str], expected_names: list[str]) -> dict[str, Any]:
    """Every exported shell must be closed, oriented, one piece and positive volume.

    Raises ValueError with an English message when a file fails.
    """
    shells: list[dict[str, Any]] = []
    for path in paths:
        if str(path).lower().endswith(".stl"):
            v, t = read_binary_stl(path)
            report = _welded_report(v, t)
            report["name"] = Path(path).name
            shells.append(report)
        elif str(path).lower().endswith(".3mf"):
            for entry in read_3mf_objects(path):
                if "vertices" not in entry:
                    continue
                report = _welded_report(entry["vertices"], entry["triangles"])
                report["name"] = entry["name"]
                shells.append(report)
    bad = [s["name"] for s in shells if not (s["closed"] and s["oriented"] and s["components"] == 1 and s["volume_cm3"] > 0)]
    if bad:
        raise ValueError("Export integrity check failed for: {parts}".replace("{parts}", ", ".join(bad)))
    if len(shells) != len(expected_names):
        raise ValueError("Exported part count does not match the design.")
    names = [s["name"] for s in shells]
    for name in expected_names:
        if not any(name in str(n) or str(n).startswith(name) for n in names) and not any(
            p.lower().endswith(".stl") for p in paths
        ):
            raise ValueError("Exported file is missing a part: {part}".replace("{part}", name))
    return {"shells": [{k: s[k] for k in ("name", "closed", "oriented", "components", "volume_cm3", "triangles")} for s in shells]}
