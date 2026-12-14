"""Scenarios for particle physics models."""

import typing as tp

from django.core import validators
from django.db import models
from django.urls import reverse
from matplotlib.figure import Figure
import numpy as np
from pandas import DataFrame
from pttools.export import Exporter
from pttools.speedup import MAX_WORKERS_DEFAULT
from pttools.ssm.settings import SSMSettings

from ptplot.methods.models import point_data
from ptplot.methods.stats import related_stats_annotations, window_stats_annotations
from ptplot.models.const import NAME_MAX_LENGTH
from ptplot.models.fields import LatexFloatField
from ptplot.models.model import Model
from ptplot.science import const
from ptplot.science.noise import Noise
from ptplot.science.plot.snr_alpha_beta import SNRFigureAlphaBeta
from ptplot.science.plot.snr_comparison import snr_comparison
from ptplot.science.plot.snr_histogram import snr_histogram_figure
from ptplot.science.plot.snr_ubarf_rstar import SNRFigureUbarfRStar
from ptplot.science.snr.grid import GridAxes, SNRGrid
from ptplot.science.snr.grid_alpha_beta import SNRGridAlphaBeta
from ptplot.science.snr.grid_comparison import ComparisonMethod, SNRGridComparison
from ptplot.science.snr.grid_ubarf_rstar import SNRGridUbarfRStar
from ptplot.science.snr.points import snr_points
from ptplot.science.spectrum import Engine
import ptplot.science.type_hints as th

if tp.TYPE_CHECKING:
    from django.db.models.expressions import BaseExpression

    # A stub-only class, as Django defines it inside a function.
    from django.db.models.fields.related_descriptors import RelatedManager

    from ptplot.models.parameter_choice import ParameterChoice

__all__ = ["Scenario"]


class Scenario(models.Model):
    """A scenario with a particular $T_*$ for a particle physics model."""

    #: Fields for which statistics are computed
    STATS_FIELDS: tp.ClassVar[tuple[str, ...]] = ("T_star", )

    model = models.ForeignKey(Model, on_delete=models.CASCADE, related_name="scenarios")
    number = models.IntegerField()
    name = models.CharField(max_length=NAME_MAX_LENGTH)
    T_star = LatexFloatField(
        verbose_name=const.T_STAR_NAME,
        verbose_name_latex=const.T_STAR_NAME_LATEX,
        validators=[validators.MinValueValidator(0)],
        null=True
    )
    description = models.TextField(blank=True)

    if tp.TYPE_CHECKING:
        # Reverse relation of the foreign key that points to this model.
        points: "RelatedManager[ParameterChoice]"

    class Meta:
        indexes = [models.Index(fields=["name"])]
        ordering = ["model", "number"]
        unique_together = ["model", "number"]

    # -----
    # Overridden methods
    # -----

    def __str__(self) -> str:
        return self.name

    def get_absolute_url(self) -> str:
        """Get the URL of the page of this scenario."""
        return reverse("model_scenario_plot", kwargs={"model_id": self.model.id, "scenario_id": self.number})

    @classmethod
    def stats_annotations(cls) -> "dict[str, BaseExpression]":
        """Annotations for the statistics of the points of each scenario, e.g. ``points__alpha_n__min``.

        See :py:func:`ptplot.methods.stats.related_stats_annotations`.
        """
        return related_stats_annotations(cls, "points")

    @classmethod
    def all_stats_annotations(cls) -> "dict[str, BaseExpression]":
        """Annotations for the statistics over all the scenarios of a queryset, e.g. ``all__T_star__min``.

        See :py:func:`ptplot.methods.stats.window_stats_annotations`.
        """
        return window_stats_annotations(cls)

    # -----
    # Properties
    # -----

    @property
    def T_star_value(self) -> float:
        """$T_*$, transition temperature of this scenario, or of the model if not set for the scenario."""
        return self.model.T_star if self.T_star is None else self.T_star

    # -----
    # Methods
    # -----

    def point_data(self) -> DataFrame:
        """Get the data of the points of this scenario as a DataFrame."""
        return point_data(self.points.all())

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
        r"""Plot the SNR of this scenario in the $(\alpha_n, \beta/H)$ plane.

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
        r"""Plot the SNR of this scenario in the $(\bar{U}_f, r_*)$ plane.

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
            exporter: Exporter | None = None,
            axes: GridAxes | None = None,
            ssm_settings: SSMSettings | None = None) -> SNRGridAlphaBeta:
        r"""Compute the SNR grid of this scenario in the $(\alpha_n, \beta/H)$ plane.

        :param engine: Which power spectrum engine to use
        :param T_star: Temperature $T_*$ at which the GWs were produced, defaults to that of the scenario
        :param g_star: Degrees of freedom $g_*$, defaults to that of the model
        :param v_wall: Wall velocity $v_\text{wall}$, defaults to that of the model
        :param name: Name of the grid in comparison figures, defaults to the name of the engine
        :param adiabatic_index: Mean adiabatic index $\Gamma$
        :param noise: Which noise curve to use
        :param max_workers: Maximum number of worker processes
        :param legacy_nucleation_cs_max:
            Use legacy $\max(v_{\text{wall}}, c_s)$ in $\tilde{\beta} \leftrightarrow r_*$ conversion
        :param exporter: Exporter to which the computed spectra are added, e.g. for saving them to an HDF5 file
        :param axes: Size and limits of the axes of the grid
        :param ssm_settings: Accuracy settings of the PTtools spectra of the SSM engine
        :return: SNR grid
        """
        data = self.point_data()
        return SNRGridAlphaBeta(
            T_star=self.T_star_value if T_star is None else T_star,
            g_star=self.model.g_star if g_star is None else g_star,
            v_wall=self.model.v_wall if v_wall is None else v_wall,
            noise=noise,
            alpha_n_points=data["alpha_n"].to_numpy(dtype=np.float64),
            beta_tilde_points=data["beta_tilde"].to_numpy(dtype=np.float64),
            v_wall_points=data["v_wall"].to_numpy(dtype=np.float64),
            labels_points=data["label"].to_list(),
            titles=self.name,
            adiabatic_index=adiabatic_index,
            engine=engine,
            name=name,
            max_workers=max_workers,
            legacy_nucleation_cs_max=legacy_nucleation_cs_max,
            ssm_settings=ssm_settings,
            exporter=exporter,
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
            exporter: Exporter | None = None,
            axes: GridAxes | None = None,
            ssm_settings: SSMSettings | None = None) -> SNRGridUbarfRStar:
        r"""Compute the SNR grid of this scenario in the $(\bar{U}_f, r_*)$ plane.

        :param engine: Which power spectrum engine to use
        :param T_star: Temperature $T_*$ at which the GWs were produced, defaults to that of the scenario
        :param g_star: Degrees of freedom $g_*$, defaults to that of the model
        :param v_wall: Wall velocity $v_\text{wall}$, defaults to that of the model
        :param name: Name of the grid in comparison figures, defaults to the name of the engine
        :param adiabatic_index: Mean adiabatic index $\Gamma$
        :param cs: Sound speed $c_s$
        :param noise: Which noise curve to use
        :param max_workers: Maximum number of worker processes
        :param legacy_nucleation_cs_max:
            Use legacy $\max(v_{\text{wall}}, c_s)$ in $\tilde{\beta} \leftrightarrow r_*$ conversion
        :param exporter: Exporter to which the computed spectra are added, e.g. for saving them to an HDF5 file
        :param axes: Size and limits of the axes of the grid
        :param ssm_settings: Accuracy settings of the PTtools spectra of the SSM engine
        :return: SNR grid
        """
        data = self.point_data()
        return SNRGridUbarfRStar(
            v_wall=self.model.v_wall if v_wall is None else v_wall,
            T_star=self.T_star_value if T_star is None else T_star,
            g_star=self.model.g_star if g_star is None else g_star,
            noise=noise,
            alpha_n_points=data["alpha_n"].to_numpy(dtype=np.float64),
            beta_tilde_points=data["beta_tilde"].to_numpy(dtype=np.float64),
            v_wall_points=data["v_wall"].to_numpy(dtype=np.float64),
            labels_points=data["label"].to_list(),
            titles=self.name,
            adiabatic_index=adiabatic_index,
            cs=cs,
            engine=engine,
            name=name,
            max_workers=max_workers,
            legacy_nucleation_cs_max=legacy_nucleation_cs_max,
            ssm_settings=ssm_settings,
            exporter=exporter,
            axes=axes
        )

    def snr_histogram(
            self,
            noise: Noise | None = None,
            engines: list[Engine] | None = None,
            common_only: bool = False,
            legacy_nucleation_cs_max: bool = const.DEFAULT_LEGACY_NUCLEATION_CS_MAX,
            exporter: Exporter | None = None,
            ssm_settings: SSMSettings | None = None,
            max_workers: int = MAX_WORKERS_DEFAULT) -> Figure:
        r"""Plot a histogram of the SNR values of the points of this scenario.

        The SNR values are computed with :py:meth:`snr_points`,
        and the histogram is drawn with :py:func:`ptplot.science.plot.snr_histogram.snr_histogram_figure`.

        :param noise: Which noise curve to use
        :param engines: Which power spectrum engines to use, defaults to all engines
        :param common_only: Plot only the points for which all the engines produced a valid SNR,
            see :py:func:`ptplot.science.plot.snr_histogram.snr_histogram_figure`
        :param legacy_nucleation_cs_max:
            Use legacy $\max(v_{\text{wall}}, c_s)$ in $\tilde{\beta} \leftrightarrow r_*$ conversion
        :param exporter: Exporter to which the computed spectra are added, e.g. for saving them to an HDF5 file
        :param ssm_settings: Accuracy settings of the PTtools spectra of the SSM engine
        :param max_workers: Maximum number of worker processes or threads
        :return: SNR histogram figure
        """
        if engines is None:
            engines = list(Engine)
        snr = self.snr_points(
            noise=noise,
            engines=engines,
            legacy_nucleation_cs_max=legacy_nucleation_cs_max,
            exporter=exporter,
            ssm_settings=ssm_settings,
            max_workers=max_workers
        )
        return snr_histogram_figure(snr, engines, common_only=common_only)

    def snr_points(
            self,
            noise: Noise | None = None,
            engines: list[Engine] | None = None,
            legacy_nucleation_cs_max: bool = const.DEFAULT_LEGACY_NUCLEATION_CS_MAX,
            exporter: Exporter | None = None,
            ssm_settings: SSMSettings | None = None,
            max_workers: int = MAX_WORKERS_DEFAULT) -> th.FloatArr2D:
        r"""Compute the SNR values of the points of this scenario.

        These can be plotted with :py:func:`ptplot.science.plot.snr_histogram.snr_histogram_figure`,
        e.g. to plot the same values multiple times, or the values of multiple scenarios in a single histogram.

        :param noise: Which noise curve to use
        :param engines: Which power spectrum engines to use, defaults to all engines
        :param legacy_nucleation_cs_max:
            Use legacy $\max(v_{\text{wall}}, c_s)$ in $\tilde{\beta} \leftrightarrow r_*$ conversion
        :param exporter: Exporter to which the computed spectra are added, e.g. for saving them to an HDF5 file
        :param ssm_settings: Accuracy settings of the PTtools spectra of the SSM engine
        :param max_workers: Maximum number of worker processes or threads
        :return: SNR values [point, engine], see :py:func:`ptplot.science.snr.points.snr_points`
        """
        data = self.point_data()
        return snr_points(
            v_wall=data["v_wall"].to_numpy(dtype=np.float64),
            alpha_n=data["alpha_n"].to_numpy(dtype=np.float64),
            beta_tilde=data["beta_tilde"].to_numpy(dtype=np.float64),
            T_star=data["T_star"].to_numpy(dtype=np.float64),
            g_star=data["g_star"].to_numpy(dtype=np.float64),
            engines=list(Engine) if engines is None else engines,
            noise=noise,
            legacy_nucleation_cs_max=legacy_nucleation_cs_max,
            ssm_settings=ssm_settings,
            exporter=exporter,
            max_workers=max_workers
        )
