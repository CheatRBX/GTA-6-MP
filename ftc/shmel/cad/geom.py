"""Геометрические помощники: оси вращения деталей, монтажные плоскости, трансформации, тесселяция."""
import math
from collections import defaultdict

import numpy as np
from OCP.BRep import BRep_Tool
from OCP.BRepAdaptor import BRepAdaptor_Surface
from OCP.BRepBndLib import BRepBndLib
from OCP.BRepGProp import BRepGProp
from OCP.BRepMesh import BRepMesh_IncrementalMesh
from OCP.BRepLib import BRepLib_ToolTriangulatedShape
from OCP.Bnd import Bnd_Box
from OCP.GeomAbs import GeomAbs_Cylinder, GeomAbs_Plane
from OCP.GProp import GProp_GProps
from OCP.TopAbs import TopAbs_FACE, TopAbs_REVERSED, TopAbs_SOLID
from OCP.TopExp import TopExp_Explorer
from OCP.TopLoc import TopLoc_Location
from OCP.TopoDS import TopoDS
from OCP.gp import gp_Ax1, gp_Dir, gp_Pnt, gp_Trsf, gp_Vec


def bbox(shape):
    b = Bnd_Box()
    BRepBndLib.Add_s(shape, b, True)
    return b.Get()


def faces(shape):
    ex = TopExp_Explorer(shape, TopAbs_FACE)
    while ex.More():
        yield TopoDS.Face_s(ex.Current())
        ex.Next()


def solids(shape):
    ex = TopExp_Explorer(shape, TopAbs_SOLID)
    while ex.More():
        yield ex.Current()
        ex.Next()


def area(face):
    p = GProp_GProps()
    BRepGProp.SurfaceProperties_s(face, p)
    return p.Mass()


def cylinders(shape):
    """[(dir(3), point(3), radius, area)] — цилиндрические грани"""
    out = []
    for f in faces(shape):
        s = BRepAdaptor_Surface(f)
        if s.GetType() == GeomAbs_Cylinder:
            c = s.Cylinder()
            ax = c.Axis()
            d = ax.Direction()
            p = ax.Location()
            out.append(((d.X(), d.Y(), d.Z()), (p.X(), p.Y(), p.Z()), c.Radius(), area(f)))
    return out


def planes(shape):
    out = []
    for f in faces(shape):
        s = BRepAdaptor_Surface(f)
        if s.GetType() == GeomAbs_Plane:
            pl = s.Plane()
            n = pl.Axis().Direction()
            if f.Orientation() == TopAbs_REVERSED:
                n = n.Reversed()
            p = pl.Location()
            out.append(((n.X(), n.Y(), n.Z()), (p.X(), p.Y(), p.Z()), area(f), f))
    return out


def main_axis(shape):
    """Ось вращения: направление и точка — по суммарной площади соосных цилиндров"""
    groups = defaultdict(float)
    reps = {}
    for d, p, r, a in cylinders(shape):
        d = np.array(d)
        if d[np.argmax(np.abs(d))] < 0:
            d = -d
        p = np.array(p)
        # проекция точки на плоскость, перпендикулярную оси (уникальная точка оси)
        p0 = p - d * np.dot(p, d)
        key = (tuple(np.round(d, 2)), tuple(np.round(p0, 1)))
        groups[key] += a
        reps[key] = (d, p0)
    if not groups:
        return None
    key = max(groups, key=groups.get)
    return reps[key]


def trsf(rot=None, t=(0, 0, 0)):
    """rot — 3x3 (строки — куда идут оси X,Y,Z старой СК в новой) или None"""
    T = gp_Trsf()
    if rot is not None:
        R = np.array(rot, dtype=float)
        T.SetValues(R[0, 0], R[0, 1], R[0, 2], t[0],
                    R[1, 0], R[1, 1], R[1, 2], t[1],
                    R[2, 0], R[2, 1], R[2, 2], t[2])
    else:
        T.SetTranslation(gp_Vec(*t))
    return T


def mat4(T):
    m = np.eye(4)
    for i in range(3):
        for j in range(4):
            m[i, j] = T.Value(i + 1, j + 1)
    return m


def from_mat4(m):
    T = gp_Trsf()
    T.SetValues(m[0, 0], m[0, 1], m[0, 2], m[0, 3], m[1, 0], m[1, 1], m[1, 2], m[1, 3],
                m[2, 0], m[2, 1], m[2, 2], m[2, 3])
    return T


def rot_to(a, b):
    """матрица поворота, переводящая единичный вектор a в b"""
    a = np.array(a, float) / np.linalg.norm(a)
    b = np.array(b, float) / np.linalg.norm(b)
    v = np.cross(a, b)
    c = float(np.dot(a, b))
    if np.linalg.norm(v) < 1e-9:
        if c > 0:
            return np.eye(3)
        # 180°: любая перпендикулярная ось
        p = np.array([1, 0, 0]) if abs(a[0]) < 0.9 else np.array([0, 1, 0])
        k = np.cross(a, p)
        k /= np.linalg.norm(k)
        return 2 * np.outer(k, k) - np.eye(3)
    vx = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])
    return np.eye(3) + vx + vx @ vx * (1 / (1 + c))


def rot_axis(axis, deg):
    axis = np.array(axis, float) / np.linalg.norm(axis)
    a = math.radians(deg)
    K = np.array([[0, -axis[2], axis[1]], [axis[2], 0, -axis[0]], [-axis[1], axis[0], 0]])
    return np.eye(3) + math.sin(a) * K + (1 - math.cos(a)) * K @ K


def M(R=None, t=(0, 0, 0)):
    m = np.eye(4)
    if R is not None:
        m[:3, :3] = R
    m[:3, 3] = t
    return m


def tessellate(shape, lin=0.15, ang=0.35):
    """-> список (vertices Nx3, normals Nx3, faces Mx3, face_index) по граням"""
    BRepMesh_IncrementalMesh(shape, lin, False, ang, True)
    out = []
    for fi, f in enumerate(faces(shape)):
        loc = TopLoc_Location()
        tri = BRep_Tool.Triangulation_s(f, loc)
        if tri is None:
            continue
        if not tri.HasNormals():
            BRepLib_ToolTriangulatedShape.ComputeNormals_s(f, tri)
        n = tri.NbNodes()
        T = loc.Transformation()
        V = np.empty((n, 3))
        Nn = np.empty((n, 3))
        for i in range(1, n + 1):
            p = tri.Node(i).Transformed(T)
            V[i - 1] = (p.X(), p.Y(), p.Z())
            d = tri.Normal(i)
            Nn[i - 1] = (d.X(), d.Y(), d.Z())
        if not loc.IsIdentity():
            R = mat4(T)[:3, :3]
            Nn = Nn @ R.T
        m = tri.NbTriangles()
        F = np.empty((m, 3), dtype=np.int64)
        rev = f.Orientation() == TopAbs_REVERSED
        for i in range(1, m + 1):
            a, b, c = tri.Triangle(i).Get()
            F[i - 1] = (a - 1, c - 1, b - 1) if rev else (a - 1, b - 1, c - 1)
        if rev:
            Nn = -Nn
        out.append((V, Nn, F, fi))
    return out
