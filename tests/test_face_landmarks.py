from types import SimpleNamespace

from motorlocal.core.face_landmarks import _valid_point


def test_face_landmark_helper_averages_valid_points():
    landmarks = [
        SimpleNamespace(x=0.2, y=0.3),
        SimpleNamespace(x=0.4, y=0.5),
        SimpleNamespace(x=1.5, y=0.5),
    ]
    point = _valid_point(landmarks, (0, 1, 2))
    assert point is not None
    assert abs(point[0] - 0.3) < 1e-9
    assert abs(point[1] - 0.4) < 1e-9


def test_face_landmark_helper_returns_none_without_valid_points():
    landmarks = [SimpleNamespace(x=float("nan"), y=0.5)]
    assert _valid_point(landmarks, (0,)) is None
