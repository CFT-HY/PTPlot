"""Particle physics models."""

from collections.abc import Iterable, Mapping, Sequence
import typing as tp

from django.core import validators
from django.db import models
from django.db.models import F
from django.db.models.functions import Abs
from django.urls import reverse
from matplotlib.figure import Figure
import numpy as np
from pandas import DataFrame
from pttools.export import Exporter
from pttools.lattice.params import LatticeRunParams
from pttools.math import as_latex
from pttools.speedup import MAX_WORKERS_DEFAULT
from pttools.ssm.settings import SSMSettings

from ptplot.methods.models import point_data
from ptplot.methods.stats import Statistic, related_stats_annotations, window_stats_annotations
from ptplot.models.const import NAME_MAX_LENGTH
from ptplot.models.fields import LatexFloatField
from ptplot.science import const
from ptplot.science.noise import Noise
from ptplot.science.plot.snr import SNRFigure, snr_figure_grid
from ptplot.science.plot.snr_alpha_beta import SNRFigureAlphaBeta
from ptplot.science.plot.snr_comparison import snr_comparison, snr_comparison_grid
from ptplot.science.plot.snr_histogram import snr_histogram_figure
from ptplot.science.plot.snr_ubarf_rstar import SNRFigureUbarfRStar
from ptplot.science.point import Point, PointBase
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
    from ptplot.models.scenario import Scenario

__all__ = ["Model"]


class Model(models.Model):
    """A particle physics model."""

    #: Fields for which statistics are computed
    STATS_FIELDS: tp.ClassVar[tuple[str, ...]] = ("T_star", "g_star", "v_wall")

    name = models.CharField(max_length=NAME_MAX_LENGTH, unique=True)
    slug = models.SlugField(max_length=NAME_MAX_LENGTH, unique=True)
    description = models.TextField(blank=True)
    notes = models.TextField(blank=True)
    v_wall = LatexFloatField(
        verbose_name="wall velocity",
        verbose_name_latex=const.V_WALL_NAME_LATEX,
        validators=[
            validators.MinValueValidator(0),
            validators.MaxValueValidator(1)
        ],
    )
    T_star = LatexFloatField(
        verbose_name=const.T_STAR_NAME,
        verbose_name_latex=const.T_STAR_NAME_LATEX,
        validators=[validators.MinValueValidator(0)]
    )
    g_star = LatexFloatField(
        verbose_name=const.G_STAR_NAME,
        verbose_name_latex=const.G_STAR_NAME_LATEX,
        validators=[validators.MinValueValidator(0)]
    )
    huge_alpha = models.BooleanField(
        verbose_name=const.HUGE_ALPHA_NAME,
        default=False
    )
    has_scenarios = models.BooleanField()

    if tp.TYPE_CHECKING:
        # Reverse relations of the foreign keys that point to this model.
        points: "RelatedManager[ParameterChoice]"
        scenarios: "RelatedManager[Scenario]"
        # Added by Count("points") when the object is fetched with the annotation.
        n_points: int
        # Added by stats_annotations() when the object is fetched with the annotations.
        points__alpha_n__min: float | None
        points__alpha_n__max: float | None
        points__alpha_n__avg: float | None
        points__beta_tilde__min: float | None
        points__beta_tilde__max: float | None
        points__beta_tilde__avg: float | None
        points__v_wall__min: float | None
        points__v_wall__max: float | None
        points__v_wall__avg: float | None
        points__T_star__min: float | None
        points__T_star__max: float | None
        points__T_star__avg: float | None
        points__g_star__min: float | None
        points__g_star__max: float | None
        points__g_star__avg: float | None
        scenarios__T_star__min: float | None
        scenarios__T_star__max: float | None
        scenarios__T_star__avg: float | None

    class Meta:
        indexes = [models.Index(fields=["name"])]
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name

    def get_absolute_url(self) -> str:
        """Get the URL of the detail page of this model."""
        return reverse("model_detail", kwargs={"model_id": self.id})

    @classmethod
    def stats_annotations(cls) -> "dict[str, BaseExpression]":
        """Annotations for the statistics of the points and scenarios of each model, e.g. ``points__alpha_n__min``.

        See :py:func:`ptplot.methods.stats.related_stats_annotations`.
        """
        return {**related_stats_annotations(cls, "points"), **related_stats_annotations(cls, "scenarios")}

    @classmethod
    def all_stats_annotations(cls) -> "dict[str, BaseExpression]":
        """Annotations for the statistics over all the models of a queryset.

        E.g. ``all__T_star__min`` and ``all__huge_alpha__true``.

        See :py:func:`ptplot.methods.stats.window_stats_annotations`.
        """
        return window_stats_annotations(cls, bool_fields=("huge_alpha", ))

    @staticmethod
    def annotated_label(
            label: str,
            x_min: float | None,
            x_max: float | None,
            default: float | None = None,
            unit: str | None = None) -> str:
        r"""Get a LaTeX label that shows the value or the range of values of a parameter.

        :param label: LaTeX symbol of the parameter
        :param x_min: Minimum value of the parameter
        :param x_max: Maximum value of the parameter
        :param default: Value to show if both the minimum and the maximum are None
        :param unit: Unit of the parameter
        :return: LaTeX label of the form ``label = value`` or ``label \in [x_min, x_max]``,
            without the math delimiters
        """
        unit_str = "" if unit is None else rf" \ \text{{{unit}}}"
        if x_min == x_max:
            return f"{label} = {default if x_min is None else as_latex(x_min)}{unit_str}"
        return rf"{label} \in [{as_latex(x_min)}, {as_latex(x_max)}]{unit_str}"

    def annotated_labels(self) -> str:
        """Get the LaTeX labels of the parameter ranges of the points and scenarios of this model.

        The model must have been fetched with the annotations of :py:meth:`stats_annotations`.
        """
        return "$" + r", \ ".join([
            self.annotated_label(r"\alpha_n", self.points__alpha_n__min, self.points__alpha_n__max),
            self.annotated_label(r"\beta/H_*", self.points__beta_tilde__min, self.points__beta_tilde__max),
            self.annotated_label(
                r"v_\text{wall}",
                self.points__v_wall__min,
                self.points__v_wall__max,
                default=self.v_wall
            ),
            self.annotated_label(
                "T_*",
                min((x for x in (self.points__T_star__min, self.scenarios__T_star__min) if x is not None),
                    default=None),
                max((x for x in (self.points__T_star__max, self.scenarios__T_star__max) if x is not None),
                    default=None),
                default=self.T_star,
                unit="GeV"
            ),
            self.annotated_label("g_*", self.points__g_star__min, self.points__g_star__max, default=self.g_star)
        ]) + "$"

    def closest_point(self, alpha_n: float) -> "ParameterChoice":
        r"""Find the point of this model whose $\alpha_n$ is closest to the given value.

        If several points are equally close, the one with the smallest number is returned.

        :param alpha_n: $\alpha_n$, phase transition strength
        :return: The closest point
        :raises ValueError: If the model has no points
        """
        point = self.points \
            .annotate(alpha_n_diff=Abs(F("alpha_n") - alpha_n)) \
            .order_by("alpha_n_diff", "number") \
            .first()
        if point is None:
            raise ValueError(f"The model {self.name} has no points.")
        return point

    def lattice_point(self, run: LatticeRunParams) -> Point:
        r"""Create a point with the parameters of a lattice simulation, e.g. for highlighting it in the SNR figures.

        The point has the $\alpha_n$ and $v_\text{wall}$ of the simulation.
        As the simulations have no $\beta/H_*$, the point has that of the point of this model
        whose $\alpha_n$ is closest to the $\alpha_n$ of the simulation, see :py:meth:`closest_point`.

        :param run: Parameters of the lattice run
        :return: The point
        :raises ValueError: If the model has no points
        """
        return Point(
            alpha_n=run.alpha_n,
            beta_tilde=self.closest_point(run.alpha_n).beta_tilde,
            v_wall=run.v_wall,
        )

    def lattice_points(self, runs: Iterable[LatticeRunParams]) -> dict[str, Point]:
        """Create points with the parameters of lattice simulations, see :py:meth:`lattice_point`.

        :param runs: Parameters of the lattice runs
        :return: Labels of the lattice runs, see :py:attr:`pttools.lattice.params.LatticeRunParams.label_short`,
            and the points
        """
        return {run.label_short: self.lattice_point(run) for run in runs}

    def point_data(self) -> DataFrame:
        """Get the data of the points of this model as a DataFrame."""
        return point_data(self.points.all())

    def point_data_by_scenario(self) -> "dict[Scenario, DataFrame]":
        """Get the data of the points of this model by scenario."""
        return {scenario: scenario.point_data() for scenario in self.scenarios.prefetch_related("points").all()}

    def point_data_by_field(self) \
            -> tuple[th.FloatArr1D, th.FloatArr1D, th.FloatArr1D, th.FloatArr1D, th.FloatArr1D, list[str], str]:
        """Get the data of the points of this model as arrays of each field."""
        data = self.point_data()
        v_wall = data["v_wall"].to_numpy(dtype=np.float64)
        alpha_n = data["alpha_n"].to_numpy(dtype=np.float64)
        beta_tilde = data["beta_tilde"].to_numpy(dtype=np.float64)
        T_star = data["T_star"].to_numpy(dtype=np.float64)
        g_star = data["g_star"].to_numpy(dtype=np.float64)
        labels = data["label"].to_list()
        titles = self.name
        return v_wall, alpha_n, beta_tilde, T_star, g_star, labels, titles

    def point_data_by_field_and_scenario(self) -> tuple[
                th.FloatArr1DOrListOfArr1D,
                th.FloatArr1DOrListOfArr1D,
                th.FloatArr1DOrListOfArr1D,
                th.FloatArr1DOrListOfArr1D,
                th.FloatArr1DOrListOfArr1D,
                list[list[str]] | list[str],
                list[str] | str]:
        """Get the data of the points of this model as arrays of each field, in lists by scenario."""
        if not self.has_scenarios:
            return self.point_data_by_field()
        scenarios = self.scenarios.prefetch_related("points").all()
        v_wall = []
        alpha_n = []
        beta_tilde = []
        T_star = []
        g_star = []
        labels = []
        titles = []

        for scenario in scenarios:
            data = scenario.point_data()
            v_wall.append(data["v_wall"].to_numpy(dtype=np.float64))
            alpha_n.append(data["alpha_n"].to_numpy(dtype=np.float64))
            beta_tilde.append(data["beta_tilde"].to_numpy(dtype=np.float64))
            T_star.append(data["T_star"].to_numpy(dtype=np.float64))
            g_star.append(data["g_star"].to_numpy(dtype=np.float64))
            labels.append(data["label"].to_list())
            titles.append(scenario.name)

        return v_wall, alpha_n, beta_tilde, T_star, g_star, labels, titles

    def point_index(self, point: "ParameterChoice") -> int:
        """Get the index of a point of this model in the arrays of :py:meth:`point_data_by_field`.

        This is also the index of the point in the points of the SNR grids created with ``by_scenario=False``.

        :param point: A point of this model
        :return: Index of the point
        :raises ValueError: If the point is not a point of this model
        """
        for i, other in enumerate(self.points.all()):
            if other.pk == point.pk:
                return i
        raise ValueError(f"The point {point} is not a point of the model {self.name}.")

    def point_T_star(self, statistic: Statistic | str = Statistic.MEAN) -> float:  # noqa: N802
        """Get a statistic of the $T_*$ of the points of this model, e.g. for computing the SNR grids.

        The $T_*$ of a point defaults to that of its scenario or model,
        see :py:attr:`ptplot.models.parameter_choice.ParameterChoice.T_star_value`.

        :param statistic: Which statistic to compute, e.g. the mean or the median
        :return: $T_*$ in GeV
        :raises ValueError: If the statistic is unknown or the model has no points
        """
        statistic = Statistic(statistic)
        T_star = self.point_data()["T_star"].to_list()
        if not T_star:
            raise ValueError(f"The model {self.name} has no points.")
        return statistic.compute(T_star)

    def snr_comparison(
            self,
            grid1: SNRGrid,
            grid2: SNRGrid,
            method: ComparisonMethod = ComparisonMethod.DEFAULT,
            label: str | None = None,
            highlights: Mapping[str, PointBase] | None = None) -> Figure:
        """Compare the SNR values of two grids.

        :param grid1: SNR grid of the reference
        :param grid2: SNR grid to compare to the reference
        :param method: How to compare the SNR values
        :param label: Label of the comparison, defaults to a label deduced from the method
            and the names of the grids
        :param highlights: Labels of the points to be highlighted, and the points,
            see :py:class:`~ptplot.science.plot.snr.SNRFigure`
        :return: Figure of the compared SNR values
        """
        return snr_comparison(
            SNRGridComparison(grid1=grid1, grid2=grid2, method=method, label=label),
            highlights=highlights
        )

    def snr_comparison_grid(
            self,
            comparisons: Sequence[SNRGridComparison],
            highlights: Mapping[str, PointBase] | None = None,
            ncols: int = 2) -> Figure:
        """Plot several comparisons of SNR grids of this model as the subplots of a single figure.

        :param comparisons: Comparisons of SNR grids,
            e.g. from :py:func:`ptplot.science.snr.grid_comparison.engine_comparisons`
        :param highlights: Labels of the points to be highlighted, and the points,
            see :py:class:`~ptplot.science.plot.snr.SNRFigure`
        :param ncols: Maximum number of columns of subplots
        :return: Figure of the compared SNR values
        """
        return snr_comparison_grid(comparisons, highlights=highlights, ncols=ncols)

    def snr_figure(
            self,
            grid: SNRGrid,
            filled: bool = False,
            highlights: Mapping[str, PointBase] | None = None) -> SNRFigure:
        """Set up the SNR figure of a grid of this model.

        :param grid: Precomputed SNR grid
        :param filled: Whether to fill the contour plot
        :param highlights: Labels of the points to be highlighted, and the points,
            see :py:class:`~ptplot.science.plot.snr.SNRFigure`
        :return: SNR figure, which can be drawn with Matplotlib or Plotly
        :raises TypeError: If the type of the grid is not supported
        """
        figure_class: type[SNRFigureAlphaBeta] | type[SNRFigureUbarfRStar]
        if isinstance(grid, SNRGridAlphaBeta):
            figure_class = SNRFigureAlphaBeta
        elif isinstance(grid, SNRGridUbarfRStar):
            figure_class = SNRFigureUbarfRStar
        else:
            raise TypeError(f"Unsupported SNR grid: {type(grid)}")
        return figure_class(
            grid=grid,  # pyrefly: ignore[bad-argument-type]
            huge_alpha=self.huge_alpha,
            filled=filled,
            highlights=highlights
        )

    def snr_figure_alpha_beta(
            self,
            grid: SNRGridAlphaBeta | None = None,
            filled: bool = False,
            highlights: Mapping[str, PointBase] | None = None) -> Figure:
        r"""Plot the SNR of this model in the $(\alpha_n, \beta/H)$ plane.

        :param grid: Precomputed SNR grid, computed with the defaults of :py:meth:`snr_grid_alpha_beta` if not given
        :param filled: Whether to fill the contour plot
        :param highlights: Labels of the points to be highlighted, and the points,
            see :py:class:`~ptplot.science.plot.snr.SNRFigure`
        :return: SNR figure
        """
        return self.snr_figure(
            grid=self.snr_grid_alpha_beta() if grid is None else grid,
            filled=filled,
            highlights=highlights
        ).matplotlib()

    def snr_figure_grid(
            self,
            grids: Sequence[SNRGrid],
            filled: bool = False,
            highlights: Mapping[str, PointBase] | None = None,
            ncols: int = 2) -> Figure:
        """Plot several SNR grids of this model as the subplots of a single figure, e.g. those of different engines.

        :param grids: Precomputed SNR grids
        :param filled: Whether to fill the contour plots
        :param highlights: Labels of the points to be highlighted, and the points,
            see :py:class:`~ptplot.science.plot.snr.SNRFigure`
        :param ncols: Maximum number of columns of subplots
        :return: SNR figure
        """
        return snr_figure_grid(
            [self.snr_figure(grid, filled=filled, highlights=highlights) for grid in grids],
            ncols=ncols
        )

    def snr_figure_ubarf_rstar(
            self,
            grid: SNRGridUbarfRStar | None = None,
            filled: bool = False,
            highlights: Mapping[str, PointBase] | None = None) -> Figure:
        r"""Plot the SNR of this model in the $(\bar{U}_f, r_*)$ plane.

        :param grid: Precomputed SNR grid, computed with the defaults of :py:meth:`snr_grid_ubarf_rstar` if not given
        :param filled: Whether to fill the contour plot
        :param highlights: Labels of the points to be highlighted, and the points,
            see :py:class:`~ptplot.science.plot.snr.SNRFigure`
        :return: SNR figure
        """
        return self.snr_figure(
            grid=self.snr_grid_ubarf_rstar() if grid is None else grid,
            filled=filled,
            highlights=highlights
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
            ssm_settings: SSMSettings | None = None,
            by_scenario: bool = True) -> SNRGridAlphaBeta:
        r"""Compute the SNR grid of this model in the $(\alpha_n, \beta/H)$ plane.

        :param engine: Which power spectrum engine to use
        :param T_star: Temperature $T_*$ at which the GWs were produced, defaults to that of the model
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
        :param by_scenario: Whether to group the points by scenario, see :py:meth:`point_data_by_field_and_scenario`.
            If False, all the points of the model are a single set, see :py:meth:`point_data_by_field`.
        :return: SNR grid
        """
        v_wall_points, alpha_n, beta_tilde, _, _, labels, titles = \
            self.point_data_by_field_and_scenario() if by_scenario else self.point_data_by_field()
        return SNRGridAlphaBeta(
            T_star=self.T_star if T_star is None else T_star,
            g_star=self.g_star if g_star is None else g_star,
            v_wall=self.v_wall if v_wall is None else v_wall,
            noise=noise,
            alpha_n_points=alpha_n,
            beta_tilde_points=beta_tilde,
            v_wall_points=v_wall_points,
            labels_points=labels,
            titles=titles,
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
            ssm_settings: SSMSettings | None = None,
            by_scenario: bool = True) -> SNRGridUbarfRStar:
        r"""Compute the SNR grid of this model in the $(\bar{U}_f, r_*)$ plane.

        :param engine: Which power spectrum engine to use
        :param T_star: Temperature $T_*$ at which the GWs were produced, defaults to that of the model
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
        :param by_scenario: Whether to group the points by scenario, see :py:meth:`point_data_by_field_and_scenario`.
            If False, all the points of the model are a single set, see :py:meth:`point_data_by_field`.
        :return: SNR grid
        """
        v_wall_points, alpha_n, beta_tilde, _, _, labels, titles = \
            self.point_data_by_field_and_scenario() if by_scenario else self.point_data_by_field()
        return SNRGridUbarfRStar(
            v_wall=self.v_wall if v_wall is None else v_wall,
            T_star=self.T_star if T_star is None else T_star,
            g_star=self.g_star if g_star is None else g_star,
            noise=noise,
            alpha_n_points=alpha_n,
            beta_tilde_points=beta_tilde,
            v_wall_points=v_wall_points,
            labels_points=labels,
            titles=titles,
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
        r"""Plot a histogram of the SNR values of the points of this model.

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
        r"""Compute the SNR values of the points of this model.

        These can be plotted with :py:func:`ptplot.science.plot.snr_histogram.snr_histogram_figure`,
        e.g. to plot the same values multiple times, or the values of multiple models in a single histogram.

        :param noise: Which noise curve to use
        :param engines: Which power spectrum engines to use, defaults to all engines
        :param legacy_nucleation_cs_max:
            Use legacy $\max(v_{\text{wall}}, c_s)$ in $\tilde{\beta} \leftrightarrow r_*$ conversion
        :param exporter: Exporter to which the computed spectra are added, e.g. for saving them to an HDF5 file
        :param ssm_settings: Accuracy settings of the PTtools spectra of the SSM engine
        :param max_workers: Maximum number of worker processes or threads
        :return: SNR values [point, engine], see :py:func:`ptplot.science.snr.points.snr_points`
        """
        v_wall, alpha_n, beta_tilde, T_star, g_star, _, _ = self.point_data_by_field()
        return snr_points(
            v_wall=v_wall, alpha_n=alpha_n, beta_tilde=beta_tilde, T_star=T_star, g_star=g_star,
            engines=list(Engine) if engines is None else engines,
            noise=noise,
            legacy_nucleation_cs_max=legacy_nucleation_cs_max,
            ssm_settings=ssm_settings,
            exporter=exporter,
            max_workers=max_workers
        )
