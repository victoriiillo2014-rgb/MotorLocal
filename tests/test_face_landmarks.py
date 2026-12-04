from types import SimpleNamespace

from motorlocal.core.face_landmarks import _analyze_geometry, _region, _valid_point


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


def test_region_returns_center_and_bounds_in_normalized_percentages():
    landmarks = [
        SimpleNamespace(x=0.2, y=0.3),
        SimpleNamespace(x=0.4, y=0.5),
        SimpleNamespace(x=1.2, y=0.5),
    ]
    result = _region(landmarks, (0, 1, 2))
    assert result is not None
    assert result["center"] == {"x_percent": 30.0, "y_percent": 40.0}
    assert result["bounds"]["left_percent"] == 20.0
    assert result["bounds"]["right_percent"] == 40.0
    assert result["landmark_count"] == 2
    assert result["coordinate_source"] == "model_estimate"
    assert result["visibility_status"] == "not_assessed"


def test_geometry_uses_only_available_eye_and_nose_anchors():
    regions = {
        "ojo_izquierdo_imagen": {"center": {"x_percent": 30.0, "y_percent": 40.0}},
        "ojo_derecho_imagen": {"center": {"x_percent": 70.0, "y_percent": 40.0}},
        "punta_nariz": {"center": {"x_percent": 52.0, "y_percent": 55.0}},
    }
    result = _analyze_geometry(regions)
    assert result["linea_ojos"]["inclinacion_grados_aproximada"] == 0.0
    assert result["desplazamiento_nariz_respecto_a_eje_ojos"]["fraccion_de_distancia_entre_ojos"] == 0.05


def test_geometry_abstains_when_eye_anchors_are_missing():
    assert _analyze_geometry({}) == {}
