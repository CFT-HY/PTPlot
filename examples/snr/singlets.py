r"""
Singlet scalar SNR figures
==========================

This script generates the SNR figures for the singlet scalar model and the $Z_2$-symmetric singlet scalar model.
Running this script takes about 10 min.

The SNR figures of the engines of :py:data:`GRID_ENGINES` are drawn as the subplots of a single figure,
and the SNR figures of all the engines are also saved individually, both unfilled and filled.
The points of a model are drawn as a single set, i.e. they are not grouped by scenario.
The SNR grids are computed with the mean $T_*$ of the points of the model instead of the $T_*$ of the model,
see :py:meth:`ptplot.models.model.Model.point_T_star`.
The range of $\alpha_n$ of the $(\alpha_n, \beta/H_*)$ figures is limited to $\alpha_n \leq 1$ by default.
The SNR grids of the non-default engines are compared to that of the default engine in a single figure.
The histograms of the SNR values of the points include all the engines.
They are drawn for each model and for the points of both models (``singlets_snr_histogram``),
both with all the valid points of each engine, and with only the points for which all the engines
produced a valid SNR (suffix ``_common``).

The parameters of the lattice simulations of :correia_2025:`\ `
(see :py:data:`pttools.lattice.chrw25.CHRW25_RUNS`) are highlighted in the SNR figures.
As the simulations have no $\beta/H_*$, the highlighted points have that of the point of the model
whose $\alpha_n$ is closest to that of the simulation, see :py:meth:`ptplot.models.model.Model.lattice_point`.
With ``--highlight-closest-points``, these closest points of the model are highlighted instead,
see :py:func:`ptplot.methods.lattice.find_closest_points`.
For each of these closest points, the GW power spectra of the simulation are compared to those of the engines,
see :py:func:`ptplot.science.plot.lattice.lattice_comparison_at_point`.
The lattice spectra are drawn only if the data of the simulations is available,
see :py:func:`pttools.lattice.chrw25.chrw25_data_dir`.
The $r_*$ of the lattice spectra is computed with the nucleation type of the simulations,
which is simultaneous nucleation, and therefore does not include the thermal suppression of nucleation
for deflagrations.
This is also the $r_*$ of the SSM spectrum with simultaneous nucleation and of the other engines.
With ``--nucleation-suppression``, they are instead evaluated at the $r_*$ of the SSM spectrum
with exponential nucleation, which includes it.
The spectra of the $960^3$ simulations of :cutting_2019:`\ ` with the same $v_\text{wall}$ and $\alpha_n$
(see :py:data:`ptplot.science.plot.lattice.CHW19_RUNS`) are drawn as well if their data is available,
see :py:func:`ptplot.science.plot.lattice.load_chw19_references`.
As in ``examples.ps.plot_lattice``, only their spectra of the GW power that has accumulated by the last time step
of the data are drawn.
These figures are drawn in the same style as those of ``examples.ps.plot_lattice``,
and CosWG24bpl is left out of them by default.
The lattice figures with the suffix ``_paper`` have no title and no SNRs in the legend,
and the SNRs are saved as CSV files in ``csv/singlets``, with the same names as the figures.

The figures are saved in the ``singlets`` subdirectory of the directory of each file format,
e.g. ``png/singlets``, and the interactive versions of the individual SNR figures as HTML files
in ``html/singlets``, see :py:meth:`ptplot.science.plot.snr.SNRFigure.plotly_html`.
The settings can be changed with the command-line arguments, see ``python -m examples.snr.singlets --help``,
or with the arguments of :py:func:`main`.
"""

import argparse
import logging
from pathlib import Path

from matplotlib.figure import Figure
import numpy as np
from pttools.lattice import CHRW25_RUNS, load_chrw25_runs
from pttools.ssm.nucleation import NucType
from pttools.utils.exceptions import log_exceptions
from pttools.utils.time import log_duration

from examples.utils import model_csv_path, save_fig, save_model_fig, save_snr_figures, snr_histograms
from ptplot.methods import find_closest_points, setup_django

if __name__ == "__main__":
    setup_django()

from ptplot.methods import Statistic, n_workers
from ptplot.models import Model
from ptplot.science.plot.lattice import lattice_comparisons, load_chw19_references
from ptplot.science.snr.grid import GridAxes, SNRGrid
from ptplot.science.snr.grid_comparison import engine_comparisons
from ptplot.science.spectrum import Engine

logger: logging.Logger = logging.getLogger(__name__)

#: Slugs of the singlet scalar models
SLUGS: tuple[str, ...] = ("singlet_jonathan", "singlet_jonathan_z2")
#: Engines whose SNR figures are drawn as the subplots of a single figure
GRID_ENGINES: tuple[Engine, ...] = (Engine.CosWG20bpl, Engine.GH21dbpl, Engine.CosWG24dbpl, Engine.SSM)
#: Subdirectory of the figures within the directory of each file format
SUBDIR: str = "singlets"
#: Default maximum $\alpha_n$ of the $(\alpha_n, \beta/H_*)$ figures
ALPHA_N_MAX: float = 1.


def create_figures(
        model: Model,
        alpha_n_max: float | None = ALPHA_N_MAX,
        T_star_statistic: Statistic = Statistic.MEAN,  # noqa: N803
        histogram_coswg24bpl: bool = True,
        highlight_closest_points: bool = False,
        max_workers: int = 1) -> np.ndarray | None:
    r"""Create the SNR figures and the histograms of a model.

    :param model: Model whose figures are created
    :param alpha_n_max: Maximum $\alpha_n$ of the $(\alpha_n, \beta/H_*)$ figures,
        or None for the default range, which covers all the points
    :param T_star_statistic: Which statistic of the $T_*$ of the points to use for the SNR grids
    :param histogram_coswg24bpl: Whether to include CosWG24bpl in the histogram
    :param highlight_closest_points: Whether to highlight the points of the model whose $\alpha_n$ is closest
        to those of the lattice simulations instead of the parameters of the simulations
    :param max_workers: Maximum number of worker processes
    :return: SNR values of the points of the model [point, engine] for the histograms,
        or ``None`` if computing them failed
    """
    T_star = model.point_T_star(T_star_statistic)
    logger.info("Using the %s T_star=%.3f GeV of the points of %s.", T_star_statistic, T_star, model.name)
    runs = CHRW25_RUNS.values()
    highlights = find_closest_points(model, runs) if highlight_closest_points else model.lattice_points(runs)
    axes = GridAxes(alpha_n_max=alpha_n_max)

    grids: dict[str, dict[Engine, SNRGrid]] = {"snr_alpha_beta": {}, "snr_ubarf_rstar": {}}
    for engine in Engine.engines(fast=True, log=True):
        for name, grid_func in (
                ("snr_alpha_beta", model.snr_grid_alpha_beta),
                ("snr_ubarf_rstar", model.snr_grid_ubarf_rstar)):
            with log_exceptions(logger, "Failed to plot %s_%s for %s", name, engine, model.name):
                grid = grid_func(
                    engine=engine, T_star=T_star, axes=axes, max_workers=max_workers, by_scenario=False
                )
                grids[name][engine] = grid
                save_snr_figures(
                    model, grid, f"{name}_{engine}", subdir=SUBDIR, highlights=highlights, log_errors=True
                )

    for name, name_grids in grids.items():
        grid_list = [name_grids[engine] for engine in GRID_ENGINES if engine in name_grids]
        for filled in (False, True):
            fig_name = f"{name}_filled" if filled else name
            with log_exceptions(logger, "Failed to plot %s for %s", fig_name, model.name):
                save(model.snr_figure_grid(grid_list, filled=filled, highlights=highlights), model, fig_name)

    with log_exceptions(logger, "Failed to plot snr_comparison for %s", model.name):
        comparisons = engine_comparisons({
            engine: grid for engine, grid in grids["snr_alpha_beta"].items() if engine in GRID_ENGINES
        })
        save(
            model.snr_comparison_grid(list(comparisons.values()), highlights=highlights, ncols=len(comparisons)),
            model, "snr_comparison"
        )

    snr = None
    with log_exceptions(logger, "Failed to compute the SNRs of the points of %s", model.name):
        snr = model.snr_points(engines=histogram_engines(histogram_coswg24bpl), max_workers=max_workers)
    if snr is not None:
        with log_exceptions(logger, "Failed to plot snr_histogram for %s", model.name):
            save_histograms(snr, histogram_coswg24bpl, model)
    return snr


def histogram_engines(coswg24bpl: bool = True) -> list[Engine]:
    """Engines of the histograms.

    :param coswg24bpl: Whether to include CosWG24bpl
    """
    return [engine for engine in Engine.engines(fast=True) if coswg24bpl or engine != Engine.CosWG24bpl]


def save(fig: Figure, model: Model, name: str) -> None:
    """Save a figure of a model in the subdirectory :py:data:`SUBDIR` of the directory of each file format."""
    save_model_fig(fig, model, name, subdir=SUBDIR)


def save_histograms(snr: np.ndarray, coswg24bpl: bool, model: Model | None = None) -> None:
    """Save the SNR histograms of a model, or of all the singlet models if ``model`` is ``None``.

    :param snr: SNR values [point, engine]
    :param coswg24bpl: Whether CosWG24bpl is included in the SNR values, see :py:func:`histogram_engines`
    :param model: Model of the histograms
    """
    for name, fig in snr_histograms(snr, histogram_engines(coswg24bpl)).items():
        if model is None:
            save_fig(fig, Path(SUBDIR) / f"singlets_{name}")
        else:
            save(fig, model, name)


@log_duration
def main(
        alpha_n_max: float | None = ALPHA_N_MAX,
        T_star_statistic: Statistic | str = Statistic.MEAN,  # noqa: N803
        histogram_coswg24bpl: bool = True,
        lattice_coswg24bpl: bool = False,
        highlight_closest_points: bool = False,
        nucleation_suppression: bool = False) -> None:
    r"""Create the figures of the singlet scalar models.

    :param alpha_n_max: Maximum $\alpha_n$ of the $(\alpha_n, \beta/H_*)$ figures,
        or None for the default range, which covers all the points
    :param T_star_statistic: Which statistic of the $T_*$ of the points to use for the SNR grids,
        e.g. ``"mean"`` or ``"median"``
    :param histogram_coswg24bpl: Whether to include CosWG24bpl in the histograms
    :param lattice_coswg24bpl: Whether to include CosWG24bpl in the comparisons with the lattice simulations
    :param highlight_closest_points: Whether to highlight the points of the models whose $\alpha_n$ is closest
        to those of the lattice simulations instead of the parameters of the simulations
    :param nucleation_suppression: Whether to compute the $r_*$ of the lattice spectra with exponential nucleation,
        which includes the thermal suppression of nucleation, instead of the nucleation type of the simulations,
        see :py:func:`ptplot.science.plot.lattice.lattice_comparison_at_point`
    """
    T_star_statistic = Statistic(T_star_statistic)  # noqa: N806
    # This is a heavy computation, so you may want to limit the number of workers on a shared system.
    max_workers = n_workers()
    logger.info("Creating the singlet figures with %d parallel workers.", max_workers)
    runs = load_chrw25_runs(missing_ok=True)
    references = load_chw19_references() if runs else {}
    # The SSM is always included, as the r_star of the lattice spectra is computed from it.
    lattice_engines = Engine.engines(strong=lattice_coswg24bpl)
    # SNR values of the points of each model for the histogram of all the models
    snr_hists: list[np.ndarray] = []
    for model in Model.objects.filter(slug__in=SLUGS).prefetch_related("points"):
        logger.info("##### Processing model: %s", model.name)
        snr_hist = create_figures(
            model,
            alpha_n_max=alpha_n_max,
            T_star_statistic=T_star_statistic,
            histogram_coswg24bpl=histogram_coswg24bpl,
            highlight_closest_points=highlight_closest_points,
            max_workers=max_workers
        )
        if snr_hist is not None:
            snr_hists.append(snr_hist)
        for name, comparison in lattice_comparisons(
                model, runs, engines=lattice_engines, references=references,
                nuc_type=NucType.EXPONENTIAL if nucleation_suppression else None).items():
            fig_name = f"lattice_{name}"
            with log_exceptions(logger, "Failed to save %s for %s", fig_name, model.name):
                comparison.save_csv(model_csv_path(model, fig_name, subdir=SUBDIR))
                save(comparison.figure(), model, fig_name)
                save(comparison.figure(title=False, snr=False), model, f"{fig_name}_paper")

    if snr_hists:
        with log_exceptions(logger, "Failed to plot the snr_histogram of all the singlet models"):
            save_histograms(np.concatenate(snr_hists), histogram_coswg24bpl)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Create the SNR figures for the singlet scalar models.")
    parser.add_argument(
        "--alpha-n-max", type=float, default=ALPHA_N_MAX,
        help=f"maximum alpha_n of the SNR alpha-beta figures (default: {ALPHA_N_MAX})"
    )
    parser.add_argument(
        "--median", action="store_true",
        help="compute the SNR grids with the median T_star of the points instead of the mean"
    )
    parser.add_argument(
        "--no-histogram-coswg24bpl", action="store_true",
        help="leave CosWG24bpl out of the histograms"
    )
    parser.add_argument(
        "--lattice-coswg24bpl", action="store_true",
        help="include CosWG24bpl in the comparisons with the lattice simulations"
    )
    parser.add_argument(
        "--highlight-closest-points", action="store_true",
        help="highlight the points of the models closest to the lattice simulations instead of their parameters"
    )
    parser.add_argument(
        "--nucleation-suppression", action="store_true",
        help="compute the r_star of the lattice spectra with exponential nucleation, "
             "which includes the thermal suppression of nucleation"
    )
    args = parser.parse_args()
    main(
        alpha_n_max=args.alpha_n_max,
        T_star_statistic=Statistic.MEDIAN if args.median else Statistic.MEAN,
        histogram_coswg24bpl=not args.no_histogram_coswg24bpl,
        lattice_coswg24bpl=args.lattice_coswg24bpl,
        highlight_closest_points=args.highlight_closest_points,
        nucleation_suppression=args.nucleation_suppression
    )
