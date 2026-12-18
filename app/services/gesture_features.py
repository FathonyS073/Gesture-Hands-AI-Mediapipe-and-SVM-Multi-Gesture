"""Canonical palm-centered, scale/rotation-normalized 21x3 hand features.

All operations are pure Python so capture, training and inference use exactly
one representation. The feature extractor does NOT use handedness probability.
"""
from __future__ import annotations
from math import atan2, cos, hypot, isfinite, pi, sin
from typing import Sequence
from app.services.gesture_classifier import Point

FEATURE_VERSION = 'palm_normalized_xyz_v1'
FEATURE_COUNT = 63
RAW_COLUMNS = tuple(f'{axis}{i}' for i in range(21) for axis in ('x','y','z'))


def feature_vector(points: Sequence[Point]) -> tuple[float, ...]:
    if len(points) != 21:
        raise ValueError('Setiap tangan harus memiliki tepat 21 landmark.')
    if any(not isfinite(v) for p in points for v in (p.x, p.y, p.z)):
        raise ValueError('Koordinat landmark harus bernilai finite.')
    wrist, middle = points[0], points[9]
    dx, dy = middle.x - wrist.x, middle.y - wrist.y
    scale = hypot(dx, dy)
    if scale < 1e-5:
        raise ValueError('Panjang telapak tangan terlalu kecil untuk normalisasi.')
    # Put wrist->middle-MCP on the negative Y axis to remove in-plane rotation.
    rotation = -pi / 2 - atan2(dy, dx)
    c, s = cos(rotation), sin(rotation)
    xy = []
    for p in points:
        x, y = (p.x-wrist.x)/scale, (p.y-wrist.y)/scale
        xy.append((c*x-s*y, s*x+c*y))
    # Mirror to a shared orientation without relying on MediaPipe handedness.
    flip = -1.0 if xy[5][0] > xy[17][0] else 1.0
    out = []
    for i, p in enumerate(points):
        out.extend((flip*xy[i][0], xy[i][1], (p.z-wrist.z)/scale))
    return tuple(out)


def raw_point_values(points: Sequence[Point]) -> tuple[float, ...]:
    if len(points) != 21:
        raise ValueError('Diperlukan 21 landmark.')
    return tuple(v for p in points for v in (p.x, p.y, p.z))


def points_from_row(row: dict[str, str]) -> tuple[Point, ...]:
    try:
        return tuple(Point(float(row[f'x{i}']),float(row[f'y{i}']),float(row[f'z{i}']))
                     for i in range(21))
    except (KeyError,ValueError,TypeError) as exc:
        raise ValueError('Baris dataset memiliki landmark yang hilang/tidak valid.') from exc
