# engines/cad/step_parser.py
from dataclasses import dataclass, asdict
from pathlib import Path
import numpy as np

from OCP.STEPControl import STEPControl_Reader
from OCP.IFSelect import IFSelect_RetDone
from OCP.Bnd import Bnd_Box
from OCP.BRepBndLib import BRepBndLib
from OCP.GProp import GProp_GProps
from OCP.BRepGProp import BRepGProp
from OCP.TopExp import TopExp_Explorer
from OCP.TopAbs import TopAbs_FACE, TopAbs_EDGE, TopAbs_VERTEX, TopAbs_SOLID
from OCP.BRepAdaptor import BRepAdaptor_Surface
from OCP.GeomAbs import GeomAbs_Cylinder, GeomAbs_Plane
from OCP.TopoDS import TopoDS


class STEPParseError(Exception):
    """Raised when a STEP file cannot be read or contains invalid geometry."""
    pass


@dataclass
class CADGeometryResult:
    volume_mm3: float
    surface_area_mm2: float
    bbox_dx_mm: float
    bbox_dy_mm: float
    bbox_dz_mm: float
    sorted_bbox_mm: list[float]
    principal_moments: list[float]
    solid_count: int
    face_count: int
    edge_count: int
    vertex_count: int
    cylindrical_face_count: int
    planar_face_count: int
    is_valid_solid: bool
    warnings: list[str]

    def to_dict(self) -> dict:
        return asdict(self)


def _count_shapes(shape, shape_type) -> int:
    explorer = TopExp_Explorer(shape, shape_type)
    count = 0
    while explorer.More():
        count += 1
        explorer.Next()
    return count


def parse_step_file(file_path: str | Path) -> CADGeometryResult:
    """
    Parse a STEP (.step / .stp) file using OpenCascade (OCP) and extract
    deterministic B-Rep geometry features.
    """
    path = Path(file_path)
    if not path.exists():
        raise STEPParseError(f"STEP file not found: {path}")

    reader = STEPControl_Reader()
    status = reader.ReadFile(str(path))
    if status != IFSelect_RetDone:
        raise STEPParseError(f"OpenCascade failed to read STEP file: {path.name}")

    reader.TransferRoots()
    shape = reader.OneShape()
    if shape.IsNull():
        raise STEPParseError(f"STEP file contains no transferable geometry: {path.name}")

    warnings: list[str] = []

    # 1. Topology counts
    solid_count = _count_shapes(shape, TopAbs_SOLID)
    face_count = _count_shapes(shape, TopAbs_FACE)
    edge_count = _count_shapes(shape, TopAbs_EDGE)
    vertex_count = _count_shapes(shape, TopAbs_VERTEX)

    if solid_count == 0:
        warnings.append("No closed solid body found (surface/shell model). Volume may be zero or unreliable.")

    # 2. Classify surface types (cylindrical vs planar faces)
    cylindrical_faces = 0
    planar_faces = 0
    face_exp = TopExp_Explorer(shape, TopAbs_FACE)
    while face_exp.More():
        face = TopoDS.Face(face_exp.Current())
        adaptor = BRepAdaptor_Surface(face)
        surf_type = adaptor.GetType()
        if surf_type == GeomAbs_Cylinder:
            cylindrical_faces += 1
        elif surf_type == GeomAbs_Plane:
            planar_faces += 1
        face_exp.Next()

    # 3. Bounding box
    bbox = Bnd_Box()
    BRepBndLib.Add_s(shape, bbox)
    cmin = bbox.CornerMin()
    cmax = bbox.CornerMax()
    xmin, ymin, zmin = cmin.X(), cmin.Y(), cmin.Z()
    xmax, ymax, zmax = cmax.X(), cmax.Y(), cmax.Z()
    dx = round(abs(xmax - xmin), 3)
    dy = round(abs(ymax - ymin), 3)
    dz = round(abs(zmax - zmin), 3)
    sorted_bbox = sorted([dx, dy, dz], reverse=True)

    # 4. Volume & principal moments of inertia (assuming uniform unit density)
    vol_props = GProp_GProps()
    BRepGProp.VolumeProperties_s(shape, vol_props)
    volume_mm3 = round(abs(vol_props.Mass()), 3)

    inertia = vol_props.MatrixOfInertia()
    mat = np.array([
        [inertia.Value(1, 1), inertia.Value(1, 2), inertia.Value(1, 3)],
        [inertia.Value(2, 1), inertia.Value(2, 2), inertia.Value(2, 3)],
        [inertia.Value(3, 1), inertia.Value(3, 2), inertia.Value(3, 3)],
    ], dtype=float)
    eigenvalues = np.linalg.eigvalsh(mat)
    principal_moments = [round(float(v), 3) for v in sorted(eigenvalues, reverse=True)]

    # 5. Surface area
    surf_props = GProp_GProps()
    BRepGProp.SurfaceProperties_s(shape, surf_props)
    surface_area_mm2 = round(abs(surf_props.Mass()), 3)

    is_valid_solid = solid_count > 0 and volume_mm3 > 0

    return CADGeometryResult(
        volume_mm3=volume_mm3,
        surface_area_mm2=surface_area_mm2,
        bbox_dx_mm=dx,
        bbox_dy_mm=dy,
        bbox_dz_mm=dz,
        sorted_bbox_mm=sorted_bbox,
        principal_moments=principal_moments,
        solid_count=solid_count,
        face_count=face_count,
        edge_count=edge_count,
        vertex_count=vertex_count,
        cylindrical_face_count=cylindrical_faces,
        planar_face_count=planar_faces,
        is_valid_solid=is_valid_solid,
        warnings=warnings,
    )
