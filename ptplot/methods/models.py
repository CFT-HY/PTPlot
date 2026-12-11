"""Methods for models."""

import typing as tp

from pandas import DataFrame

if tp.TYPE_CHECKING:
    from django.db.models import QuerySet

    from ptplot.models.parameter_choice import ParameterChoice

__all__ = ["point_data"]


def point_data(points: "QuerySet[ParameterChoice]") -> DataFrame:
    """Get the data of the points as a DataFrame."""
    return DataFrame(
        data={
            "number": [point.number for point in points],
            "alpha_n": [point.alpha_n for point in points],
            "beta_tilde": [point.beta_tilde for point in points],
            "T_star": [point.T_star_value for point in points],
            "g_star": [point.g_star_value for point in points],
            "v_wall": [point.v_wall_value for point in points],
            "label": [point.short_label for point in points]
        }
    )
