r"""
Lattice simulations at the singlet scalar points
================================================

Compare the GW power spectra of the $4096^3$ hydrodynamic lattice simulations of :correia_2025:`\ `
(see :py:data:`pttools.lattice.chrw25.CHRW25_RUNS`) with the spectra of the engines
at the $\beta/H_*$ of the singlet scalar models of ``examples.snr.singlets``,
i.e. the singlet scalar model and the $Z_2$-symmetric singlet scalar model.

The engines are given the $v_\text{wall}$ and $\alpha_n$ of the simulation,
and the $\beta/H_*$, $T_*$ and $g_*$ of the point of the model
whose $\alpha$ is closest to the $\alpha_n$ of the simulation,
see :py:func:`ptplot.science.plot.lattice.lattice_comparison_at_point`.
These $\alpha_n$ and $\beta/H_*$ are those of the triangles that highlight the simulations
in the SNR figures of ``examples.snr.singlets``, see :py:meth:`ptplot.models.model.Model.lattice_point`.
With ``--point-alpha``, the engines are instead given the $\alpha$ of the point,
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
The figures are saved as ``SLUG_chrw25_RUN_ps`` in the same subdirectory
``singlets`` of the directory of each file format as the figures of
``examples.snr.singlets``, e.g. ``png/singlets/singlet_jonathan_chrw25_deflagration_ps.png``.
The figures with the suffix ``_paper`` have no title and no SNRs in the legend.
The SNRs are saved as CSV files in ``csv/singlets``, with the same names as the figures.
The settings can be changed with the command-line arguments,
see ``python -m examples.ps.chrw25_singlets --help``, or with the arguments of :py:func:`main`.
"""

import argparse
import logging

from matplotlib.figure import Figure
from pttools.lattice import load_chrw25_runs
from pttools.ssm.nucleation import NucType
from pttools.utils.exceptions import log_exceptions
from pttools.utils.time import log_duration

from examples.utils import model_csv_path, model_fig_path, save_and_show_figs
from ptplot.methods import setup_django

if __name__ == "__main__":
    setup_django()

from examples.snr.singlets import SLUGS, SUBDIR
from ptplot.models import Model
from ptplot.science.plot.lattice import lattice_comparisons, load_chw19_references
from ptplot.science.spectrum import Engine

logger: logging.Logger = logging.getLogger(__name__)


@log_duration
def main(
        coswg24bpl: bool = False,
        nucleation_suppression: bool = False,
        point_alpha: bool = False) -> dict[str, Figure]:
    r"""Compare the spectra of the lattice simulations to those of the engines at the points of the singlet models.

    :param coswg24bpl: Whether to include CosWG24bpl
    :param nucleation_suppression: Whether to compute the $r_*$ of the lattice spectra with exponential nucleation,
        which includes the thermal suppression of nucleation, instead of the nucleation type of the simulations,
        see :py:func:`ptplot.science.plot.lattice.lattice_comparison_at_point`
    :param point_alpha: Whether to give the engines the $\alpha$ of the points instead of the $\alpha_n$
        of the simulations
    :return: Figures by their paths within the directory of each file format
    """
    runs = load_chrw25_runs(missing_ok=True)
    if not runs:
        logger.warning("The data of Correia et al. was not found. Skipping the example.")
        return {}
    references = load_chw19_references()
    # The SSM is always included, as the r_star of the lattice spectra is computed from it.
    engines = Engine.engines(strong=coswg24bpl)
    figs = {}
    for model in Model.objects.filter(slug__in=SLUGS).prefetch_related("points"):
        logger.info("##### Processing model: %s", model.name)
        for name, comparison in lattice_comparisons(
                model, runs, engines=engines, references=references,
                nuc_type=NucType.EXPONENTIAL if nucleation_suppression else None, point_alpha=point_alpha).items():
            fig_name = f"chrw25_{name}_ps"
            with log_exceptions(logger, "Failed to plot %s for %s", fig_name, model.name):
                comparison.save_csv(model_csv_path(model, fig_name, subdir=SUBDIR))
                figs[str(model_fig_path(model, fig_name, subdir=SUBDIR))] = comparison.figure()
                figs[str(model_fig_path(model, f"{fig_name}_paper", subdir=SUBDIR))] = \
                    comparison.figure(title=False, snr=False)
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
        help="give the engines the alpha of the points instead of the alpha_n of the simulations"
    )
    args = parser.parse_args()
    save_and_show_figs(main(
        coswg24bpl=args.coswg24bpl,
        nucleation_suppression=args.nucleation_suppression,
        point_alpha=args.point_alpha
    ))
