r"""
Lattice simulations and the engines
===================================

Compare the GW power spectra of the $4096^3$ hydrodynamic lattice simulations of :correia_2025:`\ `
with the spectra of the engines at the parameter values of the simulations.

The simulated spectra are those of the last time step of the data,
see :py:meth:`pttools.lattice.run_spectra.LatticeRunSpectra.last_step`,
which is also the last time step of the extrapolation of the GW power to late times,
as in the example ``examples.ps.chrw25_singlets``.
They are converted to the GW power spectrum today from the GW power spectrum $\mathcal{P}_\text{gw}$
that has accumulated by the time step (faded), and scaled to the asymptotic GW power,
see :py:attr:`ptplot.science.spectrum.lattice.PowerSpectrumLattice.omgw0_h2` and
:py:attr:`ptplot.science.spectrum.lattice.PowerSpectrumLattice.omgw0_h2_asymptote`.
The spectra converted from the GW power growth rate $\dot{\mathcal{P}}_\text{gw}$
(:py:attr:`ptplot.science.spectrum.lattice.PowerSpectrumLattice.omgw0_h2_rate`) are not drawn,
as the flow has decayed by the last time step,
and the growth rate is therefore small and noisy, and even negative at some wavenumbers.
The simulations are scale-free, as $H_n$ only enters through the Friedmann equation.
Therefore, $r_*$ is not taken from the simulations,
and the simulated spectra and the engines are evaluated at the same chosen value of $r_*$.

The SSM engine assumes exponential nucleation (faded),
whereas the bubbles of the simulations are nucleated simultaneously,
see :py:attr:`pttools.lattice.run_base.LatticeRunBase.nuc_type`.
Exponential nucleation gives a wider distribution of bubble sizes,
which shifts the peak of the SSM spectrum to lower frequencies.
Therefore, the SSM spectrum with simultaneous nucleation is also drawn when the SSM engine is enabled.

The simulated spectrum is drawn only below the lattice artifact at high $k$.

The $960^3$ simulations of :cutting_2019:`\ ` with the same $v_\text{wall}$ and $\alpha_n$ as those of
:correia_2025:`\ ` are drawn as well, see :py:data:`ptplot.science.plot.lattice.CHW19_RUNS`, if their data is available,
see :py:func:`pttools.lattice.chw19.chw19_data_dir`.
These simulations are smaller and shorter, and their data ends before the GW power could be extrapolated
to late times reliably. Therefore, only their spectra of the GW power that has accumulated by the last time step
of the data are drawn, with the color :py:data:`ptplot.science.plot.lattice.REFERENCE_COLOR`.
These runs were made with an older version of the simulation code,
whose power spectra are 10-30 % larger than the global quantities of the same runs,
see :py:mod:`pttools.lattice.chw19`.
The figures are drawn with :py:mod:`ptplot.science.plot.lattice`, in the same style as those of
``examples.ps.chrw25_singlets``. The figures with the suffix ``_paper`` have no title and no SNRs in the legend.
The figures are saved as ``chrw25_RUN_ps``, e.g. ``png/chrw25_deflagration_ps.png``,
and the SNRs as CSV files in the directory ``csv``, with the same names as the figures.
CosWG24bpl is left out by default, and it can be included with ``--coswg24bpl``,
see ``python -m examples.ps.chrw25 --help``.

The functions of this example are also used by ``examples.ps.chrw25_singlets``.
"""

import argparse
import logging
import os
import typing as tp

from matplotlib.figure import Figure
from pttools.lattice import LatticeRun, load_chrw25_runs
from pttools.utils.time import log_duration

from examples.utils import csv_path, save_and_show_figs
from ptplot.methods.generic import setup_logging
from ptplot.science import const
from ptplot.science.noise import Noise
from ptplot.science.plot.lattice import LatticeComparison, lattice_comparison, load_chw19_references
from ptplot.science.spectrum import CHRW25_NAME, CHW19_NAME, Engine, PowerSpectrumLattice, power_spectrum

logger: logging.Logger = logging.getLogger(__name__)

#: $r_*$, Hubble-scaled mean bubble spacing at which the spectra are evaluated
R_STAR: float = 0.1


def compare_lattice(
        run: LatticeRun,
        engines: tp.Iterable[Engine] | None = None,
        r_star: float = R_STAR,
        T_star: float = const.DEFAULT_T_STAR,
        g_star: float = const.DEFAULT_G_STAR,
        noise: Noise | None = None,
        reference: LatticeRun | None = None) -> LatticeComparison:
    r"""Compare the simulated GW power spectrum to the spectra of the engines.

    The engines are given $v_\text{wall}$ and $\alpha_n$ of the simulation, and $r_*$.
    The mean adiabatic index $\Gamma$ of the engines is their default,
    not that of the bag model fluid shell with these parameters,
    as that would give them information that they would not have by themselves.
    The SSM spectrum is drawn with both exponential and simultaneous nucleation,
    see :py:func:`ptplot.science.plot.lattice.ssm_curves`.

    The simulated spectrum is that of the last time step of the data, see the description of this example.
    It is drawn both as it is, and scaled by $\Omega_\text{gw}^\infty / \Omega_\text{gw}(t)$,
    see :py:attr:`ptplot.science.spectrum.lattice.PowerSpectrumLattice.asymptote_ratio`.
    The latter assumes that the shape of the spectrum no longer changes after the time step.
    The spectrum of the corresponding run of :cutting_2019:`\ ` is drawn only as it is,
    see the description of this example.

    :param run: the simulation run
    :param engines: engines to model the spectrum with, defaults to those of :py:func:`lattice_engines`
    :param r_star: $r_*$, Hubble-scaled mean bubble spacing
    :param T_star: $T_*$, temperature at the time of GW production
    :param g_star: $g_*$, degrees of freedom
    :param noise: which noise curve to use
    :param reference: the run of :cutting_2019:`\ ` with the same parameters,
        see :py:data:`ptplot.science.plot.lattice.CHW19_RUNS`
    :return: the comparison, from which the figures can be drawn
    """
    spectrum = PowerSpectrumLattice(run, r_star=r_star, T_star=T_star, g_star=g_star, name=CHRW25_NAME)
    logger.info("Plotting the power spectra of the %s run with r_star=%s.", run.name, r_star)
    logger.info("%s: Omega_gw^inf / Omega_gw(t) = %s", run.name, spectrum.asymptote_ratio)
    spectra = [
        power_spectrum(
            v_wall=run.v_wall, alpha_n=run.alpha_n, r_star=r_star,
            T_star=T_star, g_star=g_star,
            # Passing the adiabatic index to the other engines would give them
            # additional information they wouldn't have by themselves.
            # adiabatic_index=spectrum.bubble.mean_adiabatic_index,
            engine=spectrum_engine
        )
        for spectrum_engine in (lattice_engines() if engines is None else engines)
    ]
    references = [] if reference is None else [
        PowerSpectrumLattice(reference, r_star=r_star, T_star=T_star, g_star=g_star, name=CHW19_NAME)
    ]
    return lattice_comparison(
        spectrum, spectra, noise=noise, title=rf"{run.label_latex}, $r_*={r_star}$", references=references
    )


def comparison_figures(comparison: LatticeComparison, path: str | os.PathLike[str]) -> dict[str, Figure]:
    """Save the SNRs of a comparison as a CSV file, and draw its figures.

    :param comparison: the comparison
    :param path: path of the figure within the directory of each file format, without the suffix
    :return: the figure with the title and the SNRs, and the figure without them with the suffix ``_paper``,
        by their paths
    """
    comparison.save_csv(csv_path(path))
    return {
        str(path): comparison.figure(),
        f"{path}_paper": comparison.figure(title=False, snr=False),
    }


def lattice_engines(coswg24bpl: bool = False) -> list[Engine]:
    """Engines of the comparisons, which include the SSM.

    :param coswg24bpl: whether to include CosWG24bpl, which is for strong transitions only
    """
    return Engine.engines(log=True, strong=coswg24bpl)


def load_runs() -> tuple[dict[str, LatticeRun], dict[str, LatticeRun]]:
    r"""Load the runs of :correia_2025:`\ `, and those of :cutting_2019:`\ ` with the same parameters.

    :return: the runs of :correia_2025:`\ ` and the reference runs of :cutting_2019:`\ `
        by the keys of :py:data:`pttools.lattice.chrw25.CHRW25_RUNS`.
        These are empty if the data is not available.
    """
    runs = load_chrw25_runs(missing_ok=True)
    return runs, load_chw19_references() if runs else {}


@log_duration
def main(coswg24bpl: bool = False) -> dict[str, Figure]:
    """Plot the spectra of the simulations of Correia et al. and Cutting et al., and of the engines.

    :param coswg24bpl: whether to include CosWG24bpl
    :return: the figures by their paths within the directory of each file format
    """
    setup_logging()
    runs, references = load_runs()
    if not runs:
        logger.warning("The data of Correia et al. was not found. Skipping the example.")
        return {}
    figs = {}
    for name, run in runs.items():
        figs |= comparison_figures(
            compare_lattice(run, engines=lattice_engines(coswg24bpl), reference=references.get(name)),
            f"chrw25_{name}_ps"
        )
    return figs


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Compare the spectra of the lattice simulations to those of the engines."
    )
    parser.add_argument("--coswg24bpl", action="store_true", help="include CosWG24bpl")
    args = parser.parse_args()
    save_and_show_figs(main(coswg24bpl=args.coswg24bpl))
