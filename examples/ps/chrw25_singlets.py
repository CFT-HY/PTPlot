r"""
Lattice simulations at the singlet scalar points
================================================

Compare the GW power spectra of the $4096^3$ hydrodynamic lattice simulations of :correia_2025:`\ `
(see :py:data:`pttools.lattice.chrw25.CHRW25_RUNS`) with the spectra of the engines
at the $\beta/H_*$ of the singlet scalar models of ``examples.snr.singlets``,
i.e. the singlet scalar model and the $Z_2$-symmetric singlet scalar model.

The engines are given the $v_\text{wall}$ and $\alpha_n$ of the simulation,
and the $\beta/H_*$, $T_*$ and $g_*$ of the point of the model
whose $\alpha_n$ is closest to the $\alpha_n$ of the simulation,
see :py:func:`ptplot.science.plot.lattice.lattice_comparison_at_point`.
These $\alpha_n$ and $\beta/H_*$ are those of the triangles that highlight the simulations
in the SNR figures of ``examples.snr.singlets``, see :py:meth:`ptplot.models.model.Model.lattice_point`.
With ``--point-alpha``, the engines are instead given the $\alpha_n$ of the point,
as in the earlier versions of this figure.
The lattice spectra are drawn only if the data of the simulations is available,
see :py:func:`pttools.lattice.chrw25.chrw25_data_dir`.

The simulations are scale-free, and the lattice spectra are therefore evaluated at an $r_*$
computed from $\beta/H_*$ with the nucleation type of the simulations,
which is simultaneous nucleation, and therefore does not include the thermal suppression of nucleation
for deflagrations.
This is also the $r_*$ of the SSM spectrum with simultaneous nucleation and of the other engines.
With ``--nucleation-suppression``, they are instead evaluated at the $r_*$ of the SSM spectrum
with exponential nucleation, which includes it.
The spectra of the $960^3$ simulations of :cutting_2019:`\ ` with the same $v_\text{wall}$ and $\alpha_n$
(see :py:data:`ptplot.science.plot.lattice.CHW19_RUNS`) are drawn as well if their data is available,
see :py:func:`ptplot.science.plot.lattice.load_chw19_references`.
As in ``examples.ps.chrw25``, only their spectra of the GW power that has accumulated by the last time step
of the data are drawn.

The figures are drawn in the same style as those of ``examples.ps.chrw25``,
and CosWG24bpl is left out of them by default.
The figures are drawn with each version of the combined lifetime factor $J$ of GH21dbpl,
see :py:class:`ptplot.science.spectrum.lifetime.JVersion`, which is given in the title.
The figures are saved as ``SLUG_chrw25_RUN_ps`` in the same subdirectory
``singlets`` of the directory of each file format as the figures of
``examples.snr.singlets``, e.g. ``png/singlets/singlet_jonathan_chrw25_deflagration_ps.png``.
The figures with a $J$ other than the default :py:data:`ptplot.science.spectrum.gh21dbpl.GH21DBPL_J_VERSION`
have the suffix ``_J_VERSION``, e.g. ``singlet_jonathan_chrw25_deflagration_ps_J_sqrt.png``.
The figures with the suffix ``_paper`` have no title and no SNRs in the legend.
The SNRs are saved as CSV files in ``csv/singlets``, with the same names as the figures.
The settings can be changed with the command-line arguments,
see ``python -m examples.ps.chrw25_singlets --help``, or with the arguments of :py:func:`main`.
The runs are loaded, the engines chosen, and the figures and the CSV files saved
with the functions of ``examples.ps.chrw25``.
"""

import argparse
from collections.abc import Iterable
from dataclasses import replace
import logging

from matplotlib.figure import Figure
from pttools.ssm.nucleation import NucType
from pttools.utils.exceptions import log_exceptions
from pttools.utils.time import log_duration

from examples.ps.chrw25 import comparison_figures, lattice_engines, load_runs
from examples.utils import model_fig_path, save_and_show_figs
from ptplot.methods import setup_django

if __name__ == "__main__":
    setup_django()

from examples.snr.singlets import SLUGS, SUBDIR
from ptplot.models import Model
from ptplot.science.plot.lattice import lattice_comparisons
from ptplot.science.spectrum import Engine
from ptplot.science.spectrum.gh21dbpl import GH21DBPL_J_VERSION
from ptplot.science.spectrum.lifetime import JVersion

logger: logging.Logger = logging.getLogger(__name__)


@log_duration
def main(
        coswg24bpl: bool = False,
        nucleation_suppression: bool = False,
        point_alpha_n: bool = False,
        J_versions: Iterable[JVersion] = tuple(JVersion)) -> dict[str, Figure]:
    r"""Compare the spectra of the lattice simulations to those of the engines at the points of the singlet models.

    :param coswg24bpl: Whether to include CosWG24bpl
    :param nucleation_suppression: Whether to compute the $r_*$ of the lattice spectra with exponential nucleation,
        which includes the thermal suppression of nucleation, instead of the nucleation type of the simulations,
        see :py:func:`ptplot.science.plot.lattice.lattice_comparison_at_point`
    :param point_alpha_n: Whether to give the engines the $\alpha_n$ of the points instead of the $\alpha_n$
        of the simulations
    :param J_versions: Versions of the combined lifetime factor $J$ of GH21dbpl, for each of which
        the figures are drawn
    :return: Figures by their paths within the directory of each file format
    """
    runs, references = load_runs()
    if not runs:
        logger.warning("The data of Correia et al. was not found. Skipping the example.")
        return {}
    # The SSM is always included, as the r_star of the lattice spectra is computed from it.
    engines = lattice_engines(coswg24bpl)
    figs = {}
    for model in Model.objects.filter(slug__in=SLUGS).prefetch_related("points"):
        logger.info("##### Processing model: %s", model.name)
        for J_version in J_versions:
            suffix = "" if J_version == GH21DBPL_J_VERSION else f"_J_{J_version}"
            for name, comparison in lattice_comparisons(
                    model, runs, engines=engines, references=references,
                    nuc_type=NucType.EXPONENTIAL if nucleation_suppression else None, point_alpha_n=point_alpha_n,
                    engine_kwargs={Engine.GH21dbpl: {"J_version": J_version}}).items():
                fig_name = f"chrw25_{name}_ps{suffix}"
                with log_exceptions(logger, "Failed to plot %s for %s", fig_name, model.name):
                    figs |= comparison_figures(
                        replace(comparison, title=f"{comparison.title}\nGH21dbpl: {J_version.label}"),
                        model_fig_path(model, fig_name, subdir=SUBDIR)
                    )
    return figs


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Compare the spectra of the lattice simulations to those of the engines "
                    "at the points of the singlet scalar models."
    )
    parser.add_argument("--coswg24bpl", action="store_true", help="include CosWG24bpl")
    parser.add_argument(
        "--nucleation-suppression", action="store_true",
        help="compute the r_star of the lattice spectra with exponential nucleation, "
             "which includes the thermal suppression of nucleation"
    )
    parser.add_argument(
        "--point-alpha", action="store_true",
        help="give the engines the alpha_n of the points instead of the alpha_n of the simulations"
    )
    args = parser.parse_args()
    save_and_show_figs(main(
        coswg24bpl=args.coswg24bpl,
        nucleation_suppression=args.nucleation_suppression,
        point_alpha_n=args.point_alpha
    ))
