"""Parameter choices for particle physics models."""

import typing as tp

from django.core import validators
from django.core.exceptions import ValidationError
from django.db import models
from django.urls import reverse
from matplotlib.figure import Figure
import numpy as np
from pttools.export import Exporter
from pttools.math import as_latex
from pttools.speedup import MAX_WORKERS_DEFAULT
from pttools.ssm.settings import SSMSettings

from ptplot.methods.stats import window_stats_annotations
from ptplot.models.fields import LatexFloatField
from ptplot.models.model import Model
from ptplot.models.scenario import Scenario
from ptplot.science import const
from ptplot.science.noise import Noise
from ptplot.science.plot.bubble import bubble_v_figure, bubble_w_figure
from ptplot.science.plot.ps import power_spectrum_figure
from ptplot.science.plot.snr_alpha_beta import SNRFigureAlphaBeta
from ptplot.science.plot.snr_comparison import snr_comparison
from ptplot.science.plot.snr_ubarf_rstar import SNRFigureUbarfRStar
from ptplot.science.point import PointBase
from ptplot.science.snr.grid import GridAxes, SNRGrid
from ptplot.science.snr.grid_alpha_beta import SNRGridAlphaBeta
from ptplot.science.snr.grid_comparison import ComparisonMethod, SNRGridComparison
from ptplot.science.snr.grid_ubarf_rstar import SNRGridUbarfRStar
from ptplot.science.snr.points import snr_points
from ptplot.science.spectrum import Engine, PowerSpectrum, power_spectrum
import ptplot.science.type_hints as th

if tp.TYPE_CHECKING:
    from django.db.models.expressions import BaseExpression

__all__ = ["ParameterChoice"]


class ParameterChoice(PointBase, models.Model):
    """A parameter choice, aka. a point, for a particle physics model.

    See :py:class:`ptplot.science.point.PointBase` for the methods that do not depend on Django.
    """

    #: Fields for which statistics are computed
    STATS_FIELDS: tp.ClassVar[tuple[str, ...]] = ("alpha_n", "beta_tilde", "v_wall", "T_star", "g_star")

    model = models.ForeignKey(Model, on_delete=models.CASCADE, related_name="points")
    number = models.IntegerField()
    short_label = models.CharField(max_length=2)
    long_label = models.CharField(max_length=100)
    scenario = models.ForeignKey(Scenario, on_delete=models.CASCADE, null=True, related_name="points")
    # Numerical values that must be provided for the point
    alpha_n = LatexFloatField(
        verbose_name=const.ALPHA_N_NAME,
        verbose_name_latex=const.ALPHA_N_NAME_LATEX,
        validators=[
            validators.MinValueValidator(0)
        ]
    )
    beta_tilde = LatexFloatField(
        verbose_name=const.BETA_TILDE_NAME,
        verbose_name_latex=const.BETA_TILDE_NAME_LATEX,
        validators=[
            validators.MinValueValidator(0)
        ]
    )
    # Optional numerical values that override the values from the model and scenario
    v_wall = LatexFloatField(
        verbose_name=const.V_WALL_NAME,
        verbose_name_latex=const.V_WALL_NAME_LATEX,
        validators=[
            validators.MinValueValidator(0),
            validators.MaxValueValidator(1)
        ],
        null=True
    )
    T_star = LatexFloatField(
        verbose_name=const.T_STAR_NAME,
        verbose_name_latex=const.T_STAR_NAME_LATEX,
        validators=[validators.MinValueValidator(0)],
        null=True
    )
    g_star = LatexFloatField(
        verbose_name=const.G_STAR_NAME,
        verbose_name_latex=const.G_STAR_NAME_LATEX,
        validators=[validators.MinValueValidator(0)],
        null=True
    )

    class Meta:
        indexes = [models.Index(fields=["model", "number"])]
        ordering = ["model", "number"]
        unique_together = ["model", "number"]

    # -----
    # Overridden methods
    # -----

    def __str__(self) -> str:
        return self.long_label

    def get_absolute_url(self) -> str:
        """Get the URL of the page of this point."""
        return reverse("model_point_plot", kwargs={"model_id": self.model.id, "point_id": self.number})

    @classmethod
    def all_stats_annotations(cls) -> "dict[str, BaseExpression]":
        """Annotations for the statistics over all the points of a queryset, e.g. ``all__alpha_n__min``.

        See :py:func:`ptplot.methods.stats.window_stats_annotations`.
        """
        return window_stats_annotations(cls)

    def clean(self) -> None:
        """Validate that the scenario is for the same model as the parameter choice.

        :raises ValidationError: If the scenario is for a different model
        """
        super().clean()
        errors = {}
        if self.scenario is not None and self.scenario.model != self.model:
            errors["scenario"] = ValidationError("The scenario must be for the same model as the parameter choice.")
        if errors:
            raise ValidationError(errors)

    # -----
    # Properties
    # -----

    @property
    def alpha_n_value(self) -> float:
        r"""$\alpha_n$, phase transition strength of this point."""
        return self.alpha_n

    @property
    def beta_tilde_value(self) -> float:
        r"""$\tilde{\beta} = \beta/H_*$, inverse phase transition duration of this point."""
        return self.beta_tilde

    @property
    def g_star_value(self) -> float:
        """$g_*$, degrees of freedom of this point, or of the model if not set for the point."""
        return self.model.g_star if self.g_star is None else self.g_star

    @property
    def v_wall_value(self) -> float:
        r"""$v_\text{wall}$, wall velocity of this point, or of the model if not set for the point."""
        return self.model.v_wall if self.v_wall is None else self.v_wall

    @property
    def title(self) -> str:
        r"""Title of the figures of this point, containing $\alpha_n$, $\beta/H_*$, $v_\text{wall}$, $T_*$ and $g_*$."""
        return self.figure_title()

    @property
    def T_star_value(self) -> float:
        """$T_*$, transition temperature of this point, or of the scenario or the model if not set for the point."""
        return self.T_star \
            if self.T_star is not None \
            else self.scenario.T_star_value if self.scenario is not None \
            else self.model.T_star

    # -----
    # Methods
    # -----

    def bubble_v_figure(self) -> Figure:
        r"""Plot the fluid velocity profile $v(\xi)$ of the SSM bubble of this point.

        See :py:func:`ptplot.science.plot.bubble.bubble_v_figure`.

        :return: Fluid velocity profile figure, titled with the parameters of this point
        """
        return bubble_v_figure(v_wall=self.v_wall_value, alpha_n=self.alpha_n, title=self.title)

    def bubble_w_figure(self) -> Figure:
        r"""Plot the enthalpy profile $w(\xi)/w_n$ of the SSM bubble of this point.

        See :py:func:`ptplot.science.plot.bubble.bubble_w_figure`.

        :return: Enthalpy profile figure, titled with the parameters of this point
        """
        return bubble_w_figure(v_wall=self.v_wall_value, alpha_n=self.alpha_n, title=self.title)

    def csv(
            self,
            noise: Noise | None = None,
            engine: Engine = Engine.DEFAULT,
            legacy_nucleation_cs_max: bool = const.DEFAULT_LEGACY_NUCLEATION_CS_MAX,
            ssm_settings: SSMSettings | None = None) -> str:
        r"""Export the power spectrum of this point as CSV.

        :param noise: Which noise curve to use
        :param engine: Which power spectrum engine to use
        :param legacy_nucleation_cs_max:
            Use legacy $\max(v_{\text{wall}}, c_s)$ in $\tilde{\beta} \leftrightarrow r_*$ conversion
        :param ssm_settings: Accuracy settings of the PTtools spectra of the SSM engine
        :return: CSV data
        :raises ValueError: If no CSV data was produced
        """
        csv = power_spectrum(
            T_star=self.T_star_value,
            g_star=self.g_star_value,
            v_wall=self.v_wall_value,
            alpha_n=self.alpha_n,
            beta_tilde=self.beta_tilde,
            engine=engine,
            legacy_nucleation_cs_max=legacy_nucleation_cs_max,
            ssm_settings=ssm_settings
        ).csv(noise=noise)
        if csv is None:
            raise ValueError("Got no CSV data.")
        return csv

    def figure_title(self, v_wall: bool = True, alpha_n: bool = True) -> str:
        r"""Title of the figures of this point, containing $\alpha_n$, $\beta/H_*$, $v_\text{wall}$, $T_*$ and $g_*$.

        :param v_wall: Whether to include $v_\text{wall}$, e.g. not when the figure uses another $v_\text{wall}$
        :param alpha_n: Whether to include $\alpha_n$, e.g. not when the figure uses another $\alpha_n$
        :return: Title
        """
        return ", ".join([
            *([rf"$\alpha_n = {as_latex(self.alpha_n)}$"] if alpha_n else []),
            rf"$\beta/H_* = {as_latex(self.beta_tilde)}$",
            *([rf"$v_\mathrm{{w}} = {as_latex(self.v_wall_value)}$"] if v_wall else []),
            rf"$T_* = {as_latex(self.T_star_value)}$ GeV",
            rf"$g_* = {as_latex(self.g_star_value)}$",
        ])

    def power_spectrum(
            self,
            engine: Engine = Engine.DEFAULT,
            v_wall: float | None = None,
            legacy_nucleation_cs_max: bool = const.DEFAULT_LEGACY_NUCLEATION_CS_MAX,
            ssm_settings: SSMSettings | None = None,
            **kwargs: tp.Any) -> PowerSpectrum:
        r"""Create the power spectrum of this parameter choice.

        :param engine: Which power spectrum engine to use
        :param v_wall: $v_\text{wall}$, wall velocity, defaults to that of this point.
            It also affects the conversion of the $\beta/H_*$ of this point to $r_*$.
        :param legacy_nucleation_cs_max:
            Use legacy $\max(v_{\text{wall}}, c_s)$ in $\tilde{\beta} \leftrightarrow r_*$ conversion
        :param ssm_settings: Accuracy settings of the PTtools spectra of the SSM engine
        :param kwargs: Parameters that override those of this point,
            see :py:func:`ptplot.science.spectrum.create.power_spectrum`.
            E.g. ``beta_tilde=None, r_star=...`` gives the spectrum the $r_*$ instead of the $\beta/H$ of this point.
        :return: Power spectrum
        """
        params: dict[str, tp.Any] = {
            "T_star": self.T_star_value,
            "g_star": self.g_star_value,
            "v_wall": self.v_wall_value if v_wall is None else v_wall,
            "alpha_n": self.alpha_n,
            "beta_tilde": self.beta_tilde,
        }
        return power_spectrum(
            engine=engine,
            legacy_nucleation_cs_max=legacy_nucleation_cs_max,
            ssm_settings=ssm_settings,
            **(params | kwargs)
        )

    def power_spectrum_figure(
            self,
            noise: Noise | None = None,
            engine: Engine | str | tp.Iterable[Engine] | None = None,
            legacy_nucleation_cs_max: bool = const.DEFAULT_LEGACY_NUCLEATION_CS_MAX,
            strong: bool | None = None,
            ssm_settings: SSMSettings | None = None) -> Figure:
        r"""Plot the power spectrum of this parameter choice.

        :param noise: Which noise curve to use
        :param engine: Engine, or multiple engines, whose spectra are drawn in the same figure.
            Defaults to all engines, except those for strong transitions only, see ``strong``.
            A single engine can also be given as a string, as that's what the forms provide.
        :param legacy_nucleation_cs_max:
            Use legacy $\max(v_{\text{wall}}, c_s)$ in $\tilde{\beta} \leftrightarrow r_*$ conversion
        :param strong: Include the engines for strong transitions only,
            see :py:meth:`ptplot.science.spectrum.engine.Engine.engines`.
            Defaults to including them if the engines are given, and excluding them otherwise.
        :param ssm_settings: Accuracy settings of the PTtools spectra of the SSM engine
        :return: Power spectrum figure, titled with the parameters of this point
        """
        return power_spectrum_figure(
            spectra=[
                self.power_spectrum(
                    engine=spectrum_engine,
                    legacy_nucleation_cs_max=legacy_nucleation_cs_max,
                    ssm_settings=ssm_settings
                )
                for spectrum_engine in Engine.engines(engine, strong=bool(engine) if strong is None else strong)
            ],
            noise=noise,
            title=self.title
        )

    def snr(
            self,
            noise: Noise | None = None,
            engines: list[Engine] | None = None,
            legacy_nucleation_cs_max: bool = const.DEFAULT_LEGACY_NUCLEATION_CS_MAX,
            exporter: Exporter | None = None,
            ssm_settings: SSMSettings | None = None,
            max_workers: int = MAX_WORKERS_DEFAULT) -> th.FloatArr1D:
        r"""Compute the SNR values of this point with each engine.

        :param noise: Which noise curve to use
        :param engines: Which power spectrum engines to use, defaults to all engines
        :param legacy_nucleation_cs_max:
            Use legacy $\max(v_{\text{wall}}, c_s)$ in $\tilde{\beta} \leftrightarrow r_*$ conversion
        :param exporter: Exporter to which the computed spectra are added, e.g. for saving them to an HDF5 file
        :param ssm_settings: Accuracy settings of the PTtools spectra of the SSM engine
        :param max_workers: Maximum number of worker processes or threads
        :return: SNR values [engine], NaN where the computation failed,
            see :py:func:`ptplot.science.snr.points.snr_points`
        """
        return snr_points(
            v_wall=np.array([self.v_wall_value]),
            alpha_n=np.array([self.alpha_n]),
            beta_tilde=np.array([self.beta_tilde]),
            T_star=np.array([self.T_star_value]),
            g_star=np.array([self.g_star_value]),
            engines=list(Engine) if engines is None else engines,
            noise=noise,
            legacy_nucleation_cs_max=legacy_nucleation_cs_max,
            ssm_settings=ssm_settings,
            exporter=exporter,
            max_workers=max_workers
        )[0]

    def snr_comparison(
            self,
            grid1: SNRGrid,
            grid2: SNRGrid,
            method: ComparisonMethod = ComparisonMethod.DEFAULT,
            label: str | None = None) -> Figure:
        """Compare the SNR values of two grids.

        :param grid1: SNR grid of the reference
        :param grid2: SNR grid to compare to the reference
        :param method: How to compare the SNR values
        :param label: Label of the comparison, defaults to a label deduced from the method
            and the names of the grids
        :return: Figure of the compared SNR values
        """
        return snr_comparison(
            SNRGridComparison(grid1=grid1, grid2=grid2, method=method, label=label)
        )

    def snr_figure_alpha_beta(
            self,
            grid: SNRGridAlphaBeta | None = None,
            filled: bool = False) -> Figure:
        r"""Plot the SNR of this point in the $(\alpha_n, \beta/H)$ plane.

        :param grid: Precomputed SNR grid, computed with the defaults of :py:meth:`snr_grid_alpha_beta` if not given
        :param filled: Whether to fill the contour plot
        :return: SNR figure
        """
        return SNRFigureAlphaBeta(
            grid=self.snr_grid_alpha_beta() if grid is None else grid,
            huge_alpha=self.model.huge_alpha,
            filled=filled
        ).matplotlib()

    def snr_figure_ubarf_rstar(
            self,
            grid: SNRGridUbarfRStar | None = None,
            filled: bool = False) -> Figure:
        r"""Plot the SNR of this point in the $(\bar{U}_f, r_*)$ plane.

        :param grid: Precomputed SNR grid, computed with the defaults of :py:meth:`snr_grid_ubarf_rstar` if not given
        :param filled: Whether to fill the contour plot
        :return: SNR figure
        """
        return SNRFigureUbarfRStar(
            grid=self.snr_grid_ubarf_rstar() if grid is None else grid,
            huge_alpha=self.model.huge_alpha,
            filled=filled
        ).matplotlib()

    def snr_grid_alpha_beta(
            self,
            engine: Engine = Engine.DEFAULT,
            T_star: float | None = None,
            g_star: float | None = None,
            v_wall: float | None = None,
            name: str | None = None,
            adiabatic_index: float = const.DEFAULT_ADIABATIC_INDEX,
            noise: Noise | None = None,
            max_workers: int = MAX_WORKERS_DEFAULT,
            legacy_nucleation_cs_max: bool = const.DEFAULT_LEGACY_NUCLEATION_CS_MAX,
            axes: GridAxes | None = None,
            ssm_settings: SSMSettings | None = None) -> SNRGridAlphaBeta:
        r"""Compute the SNR grid of this point in the $(\alpha_n, \beta/H)$ plane.

        :param engine: Which power spectrum engine to use
        :param T_star: Temperature $T_*$ at which the GWs were produced, defaults to that of the point
        :param g_star: Degrees of freedom $g_*$, defaults to that of the point
        :param v_wall: Wall velocity $v_\text{wall}$, defaults to that of the point
        :param name: Name of the grid in comparison figures, defaults to the name of the engine
        :param adiabatic_index: Mean adiabatic index $\Gamma$
        :param noise: Which noise curve to use
        :param max_workers: Maximum number of worker processes
        :param legacy_nucleation_cs_max:
            Use legacy $\max(v_{\text{wall}}, c_s)$ in $\tilde{\beta} \leftrightarrow r_*$ conversion
        :param axes: Size and limits of the axes of the grid
        :param ssm_settings: Accuracy settings of the PTtools spectra of the SSM engine
        :return: SNR grid
        """
        return SNRGridAlphaBeta(
            T_star=self.T_star_value if T_star is None else T_star,
            g_star=self.g_star_value if g_star is None else g_star,
            v_wall=self.v_wall_value if v_wall is None else v_wall,
            noise=noise,
            alpha_n_points=self.alpha_n,
            beta_tilde_points=self.beta_tilde,
            v_wall_points=self.v_wall_value,
            labels_points=self.short_label,
            adiabatic_index=adiabatic_index,
            engine=engine,
            name=name,
            max_workers=max_workers,
            legacy_nucleation_cs_max=legacy_nucleation_cs_max,
            ssm_settings=ssm_settings,
            axes=axes
        )

    def snr_grid_ubarf_rstar(
            self,
            engine: Engine = Engine.DEFAULT,
            T_star: float | None = None,
            g_star: float | None = None,
            v_wall: float | None = None,
            name: str | None = None,
            adiabatic_index: float = const.DEFAULT_ADIABATIC_INDEX,
            cs: float = const.CS0,
            noise: Noise | None = None,
            max_workers: int = MAX_WORKERS_DEFAULT,
            legacy_nucleation_cs_max: bool = const.DEFAULT_LEGACY_NUCLEATION_CS_MAX,
            axes: GridAxes | None = None,
            ssm_settings: SSMSettings | None = None) -> SNRGridUbarfRStar:
        r"""Compute the SNR grid of this point in the $(\bar{U}_f, r_*)$ plane.

        :param engine: Which power spectrum engine to use
        :param T_star: Temperature $T_*$ at which the GWs were produced, defaults to that of the point
        :param g_star: Degrees of freedom $g_*$, defaults to that of the point
        :param v_wall: Wall velocity $v_\text{wall}$, defaults to that of the point
        :param name: Name of the grid in comparison figures, defaults to the name of the engine
        :param adiabatic_index: Mean adiabatic index $\Gamma$
        :param cs: Sound speed $c_s$
        :param noise: Which noise curve to use
        :param max_workers: Maximum number of worker processes
        :param legacy_nucleation_cs_max:
            Use legacy $\max(v_{\text{wall}}, c_s)$ in $\tilde{\beta} \leftrightarrow r_*$ conversion
        :param axes: Size and limits of the axes of the grid
        :param ssm_settings: Accuracy settings of the PTtools spectra of the SSM engine
        :return: SNR grid
        """
        return SNRGridUbarfRStar(
            v_wall=self.v_wall_value if v_wall is None else v_wall,
            T_star=self.T_star_value if T_star is None else T_star,
            g_star=self.g_star_value if g_star is None else g_star,
            noise=noise,
            alpha_n_points=self.alpha_n,
            beta_tilde_points=self.beta_tilde,
            v_wall_points=self.v_wall_value,
            labels_points=self.short_label,
            adiabatic_index=adiabatic_index,
            cs=cs,
            engine=engine,
            name=name,
            max_workers=max_workers,
            legacy_nucleation_cs_max=legacy_nucleation_cs_max,
            ssm_settings=ssm_settings,
            axes=axes
        )
