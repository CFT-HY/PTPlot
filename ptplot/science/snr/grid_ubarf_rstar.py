#!/usr/bin/env python3

r"""SNR grid for the $(\bar{U}_f, r_*)$ plane."""

from pathlib import Path
import sys

import numpy as np
from pttools.export import Exporter
from pttools.models import Model
from pttools.speedup import MAX_WORKERS_DEFAULT
from pttools.ssm.settings import SSMSettings

if __name__ == "__main__" and __package__ is None:
    sys.path.append(str(Path(__file__).resolve().parents[2]))

from ptplot.science.const import (
    CS0,
    DEFAULT_ADIABATIC_INDEX,
    DEFAULT_LOG_PROGRESS_PERCENTAGE,
    DEFAULT_R_STAR_RANGE,
    DEFAULT_UBARF_RANGE,
    DEFAULT_V_WALL,
)
from ptplot.science.noise import Noise, noise_curve
from ptplot.science.parsing import PTPlotParser
from ptplot.science.point import PointBase
from ptplot.science.snr.grid import GridAxes, SNRGrid
from ptplot.science.spectrum.engine import Engine
from ptplot.science.spectrum.ssm import BAG
import ptplot.science.type_hints as th
from ptplot.science.utils import log_range, ubarf_rstar_from_alpha_beta

__all__ = ["SNRGridUbarfRStar"]


class SNRGridUbarfRStar(SNRGrid):
    r"""SNR values on a grid of $(\bar{U}_f, r_*)$ points."""

    X_NAME = "ubarf"
    Y_NAME = "r_star"
    X_LABEL_LATEX = r"$\overline{U}_{\rm f}$"
    Y_LABEL_LATEX = r"$r_* = H_{\rm n} R_*$"
    X_LABEL_HTML = "Ū<sub>f</sub>"
    Y_LABEL_HTML = "r<sub>*</sub> = H<sub>n</sub> R<sub>*</sub>"

    def __init__(
            self,
            v_wall: float,
            T_star: float,
            g_star: float,
            alpha_n_points: th.FloatOrArrOrListOfArr1D | None = None,
            beta_tilde_points: th.FloatOrArrOrListOfArr1D | None = None,
            v_wall_points: th.FloatOrArrOrListOfArr1D | None = None,
            labels_points: th.StrOrListOrNestedList | None = None,
            titles: th.StrOrList | None = None,
            ubarf: th.FloatArr1D | None = None,
            r_star: th.FloatArr1D | None = None,
            adiabatic_index: float = DEFAULT_ADIABATIC_INDEX,
            f_star0_factor: float = 1.,
            cs: float = CS0,
            engine: Engine = Engine.DEFAULT,
            model: Model = BAG,
            name: str | None = None,
            noise: Noise | None = None,
            log_progress_percentage: float | None = DEFAULT_LOG_PROGRESS_PERCENTAGE,
            max_workers: int = MAX_WORKERS_DEFAULT,
            legacy_nucleation_cs_max: bool = False,
            exporter: Exporter | None = None,
            axes: GridAxes | None = None,
            ssm_settings: SSMSettings | None = None):
        r"""Calculate SNR for a grid of $(\bar{U}_f, r_*)$ points.

        The points are converted from $(\alpha_n, \beta/H)$ to $(\bar{U}_f, r_*)$,
        and the grid ranges are deduced from them, unless the ranges are given explicitly.

        :param v_wall: Wall velocity $v_\text{wall}$
        :param T_star: Temperature $T_*$ at which the GWs were produced
        :param g_star: Degrees of freedom $g_*$
        :param alpha_n_points: Phase transition strengths $\alpha_n$[scenario, point] to be drawn on the grid
        :param beta_tilde_points: Inverse phase transition durations
            $\frac{\beta}{H}$[scenario, point] to be drawn on the grid
        :param v_wall_points: Wall velocities $v_\text{wall}$[scenario, point] of the points
        :param labels_points: Labels of the points [scenario, point]
        :param titles: Titles of the scenarios
        :param ubarf: Range of $\bar{U}_f$ values
        :param r_star: Range of $r_*$ values
        :param adiabatic_index: Mean adiabatic index $\Gamma$
        :param f_star0_factor: Correction factor for $f_{\ast,0}$,
            see :py:class:`~ptplot.science.spectrum.base.PowerSpectrum`
        :param cs: Sound speed $c_s$
        :param engine: Which power spectrum engine to use
        :param model: Equation of state model of PTtools for the SSM engine,
            see :py:class:`~ptplot.science.snr.grid.SNRGrid`.
            It's also used for $\delta_n$ in the conversion of the points to $\bar{U}_f$,
            in the same way as in the conversion of the grid of the SSM engine from $\bar{U}_f$ to $\alpha_n$,
            which is done with :py:meth:`pttools.models.model.Model.alpha_n_from_ubarf`.
            The SNR is NaN for the $\bar{U}_f$ values that correspond to $\alpha_n$
            outside the valid range of the model.
        :param name: Name of the grid in comparison figures, defaults to the name of the engine
        :param noise: Which noise curve to use
        :param log_progress_percentage: Log the progress every $x$ %. Set to None to disable the logging.
        :param max_workers: Maximum number of worker processes
        :param legacy_nucleation_cs_max:
            Use legacy $\max(v_{\text{wall}}, c_s)$ in $\tilde{\beta} \leftrightarrow r_*$ conversion
        :param exporter: Exporter to which the computed spectra are added,
            see :py:class:`~ptplot.science.snr.grid.SNRGrid`
        :param axes: Size and limits of the axes, used for the ranges that are not given explicitly
        :param ssm_settings: Accuracy settings of the PTtools spectra of the SSM engine
        """
        if axes is None:
            axes = GridAxes()
        self.cs: float = cs
        self.v_wall_points: th.FloatOrArrOrList1D2D | None
        ubarf_points: th.FloatOrArrOrList1D2D | None
        r_star_points: th.FloatOrArrOrList1D2D | None
        if alpha_n_points is not None and beta_tilde_points is not None:
            self.v_wall_points, ubarf_points, r_star_points, labels_points = ubarf_rstar_from_alpha_beta(
                v_wall=v_wall if v_wall_points is None else v_wall_points,
                alpha_n=alpha_n_points,
                beta_tilde=beta_tilde_points,
                labels=labels_points,
                model=model,
                cs=cs,
                adiabatic_index=adiabatic_index,
                legacy_nucleation_cs_max=legacy_nucleation_cs_max
            )
            if ubarf is None:
                ubarf = log_range(
                    ubarf_points, DEFAULT_UBARF_RANGE,
                    size=axes.size, range_min=axes.ubarf_min, range_max=axes.ubarf_max
                )
            if r_star is None:
                r_star = log_range(
                    r_star_points, DEFAULT_R_STAR_RANGE,
                    size=axes.size, range_min=axes.r_star_min, range_max=axes.r_star_max
                )
        else:
            if ubarf is None:
                raise ValueError("Provide either ubarf or alpha_n_points.")
            if r_star is None:
                raise ValueError("Provide either r_star or beta_tilde_points.")
            self.v_wall_points = None
            ubarf_points = None
            r_star_points = None
            labels_points = None

        super().__init__(
            x=ubarf,
            y=r_star,
            T_star=T_star, g_star=g_star, v_wall=v_wall,
            x_points=ubarf_points, y_points=r_star_points, labels_points=labels_points, titles=titles,
            noise=noise, adiabatic_index=adiabatic_index, f_star0_factor=f_star0_factor, engine=engine, model=model,
            name=name,
            ubarf_rstar=True,
            log_progress_percentage=log_progress_percentage,
            max_workers=max_workers,
            legacy_nucleation_cs_max=legacy_nucleation_cs_max,
            exporter=exporter,
            ssm_settings=ssm_settings
        )

    @property
    def ubarf(self) -> th.FloatArr1D:
        r"""Range of $\bar{U}_f$ values of the grid."""
        return self.x

    @property
    def r_star(self) -> th.FloatArr1D:
        r"""Range of $r_*$ values of the grid."""
        return self.y

    @property
    def ubarf_points(self) -> th.FloatOrArrOrList1D2D | None:
        r"""$\bar{U}_f$ values of the points to be drawn on the grid."""
        return self.x_points

    @property
    def r_star_points(self) -> th.FloatOrArrOrList1D2D | None:
        r"""$r_*$ values of the points to be drawn on the grid."""
        return self.y_points

    def point_coords(self, point: PointBase) -> tuple[float, float]:
        r"""Get the $\bar{U}_f$ and $r_*$ of a point, see :py:meth:`SNRGrid.point_coords`.

        They are computed in the same way as those of the points of the grid,
        see :py:func:`ptplot.science.utils.ubarf_rstar_from_alpha_beta`.
        """
        return (
            point.ubarf(model=self.model, cs=self.cs, adiabatic_index=self.adiabatic_index),
            point.r_star(cs=self.cs, legacy_nucleation_cs_max=self.legacy_nucleation_cs_max)
        )


def main() -> None:
    """Script for command-line use."""
    # Todo: enable the v_wall argument
    parser = PTPlotParser(
        description="Computes signal-to-noise contour to a file.",
        v_wall_alpha_beta_tilde=False,
        noise=True,
        engine=True
    )
    args = parser.parse_args()
    noise = noise_curve(obs_years=args.obs_years, eb=args.noise_eb, gb=args.noise_gb)
    grid = SNRGridUbarfRStar(
        v_wall=DEFAULT_V_WALL, T_star=args.Tstar, g_star=args.gstar,
        noise=noise, engine=args.engine,
        ubarf=DEFAULT_UBARF_RANGE, r_star=DEFAULT_R_STAR_RANGE
    )

    # Use the noise curve to name the output file
    destination = \
        f"{noise.file_name}_Tn_{args.Tstar}_gstar_{args.gstar}_{args.engine}_precomputed.npz"

    np.savez(
        destination,
        tshHn=grid.shock_times,
        snr=grid.snr,
        log10HnRstar=np.log10(grid.r_star),
        log10Ubarf=np.log10(grid.ubarf)
    )
    print("Wrote SNR contour to:", destination)


if __name__ == "__main__":
    main()
