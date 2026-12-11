#!/usr/bin/env python3

"""Power spectrum plotting."""

from dataclasses import dataclass
from pathlib import Path
import sys
import typing as tp

from matplotlib import rc_context
from matplotlib.figure import Figure
from pttools.math.formatting import as_latex

if __name__ == "__main__" and __package__ is None:
    sys.path.append(str(Path(__file__).resolve().parents[3]))

from pttools.plot.lock import matplotlib_lock

from ptplot.science import const
from ptplot.science.noise import Noise, resolve_noise
from ptplot.science.parsing import PTPlotParser
from ptplot.science.plot.utils import DEFAULT_RC_CONTEXT, add_text, fig_to_svg, title_pad, watermark
from ptplot.science.spectrum import CosWG20bpl, PowerSpectrum, power_spectrum
import ptplot.science.type_hints as th

__all__ = ["TOTAL_LINESTYLE", "TURB_LINESTYLE", "YLIM", "SpectrumCurve", "power_spectrum_figure"]

#: Line style of the turbulence curves, when multiple spectra are drawn in the same figure.
TURB_LINESTYLE: str = "--"
#: Line style of the total curves, when multiple spectra are drawn in the same figure.
TOTAL_LINESTYLE: str = ":"
#: Default limits of the y-axis
YLIM: tuple[float, float] = (1e-16, 1e-8)


@dataclass(frozen=True, slots=True)
class SpectrumCurve:
    r"""A precomputed GW power spectrum to be drawn in :py:func:`power_spectrum_figure`, e.g. that of a simulation."""

    #: $f$, frequencies in Hz
    f: th.FloatArr1D
    #: $h^2 \mathcal{P}_\text{gw,0}(f)$, GW power spectrum today multiplied by $h^2$
    omgw0_h2: th.FloatArr1D
    #: Label of the curve in the legend, to which the SNR is appended
    label: str
    color: str = "black"
    linestyle: str = "-"
    #: SNR of the curve, e.g. if it has already been computed. If not given, it's computed against the noise curve.
    snr: float | None = None


@matplotlib_lock
def power_spectrum_figure(
        spectra: PowerSpectrum | tp.Iterable[PowerSpectrum],
        noise: Noise | None = None,
        sw_only: bool = True,
        title: str | None = None,
        curves: tp.Iterable[SpectrumCurve] = (),
        ylim: tuple[float, float] = YLIM,
        snr: bool = True) -> Figure:
    r"""Produce the power spectrum plot.

    The engine and the SNR of each spectrum are printed in the legend.
    When multiple spectra are drawn, each of them is drawn with the color of its engine,
    and the components of a spectrum are distinguished from each other by their line styles.
    The sound wave curve of each spectrum is drawn with the line style of its engine.
    When the turbulence curves are drawn, the components are also named in the legend.

    :param spectra: power spectrum, or multiple power spectra to be drawn in the same figure
    :param noise: Which noise curve to use
    :param sw_only: Whether to ignore turbulence
    :param title: Title of the figure, which is drawn above the watermark
    :param curves: Precomputed spectra to be drawn before the spectra of the engines, e.g. those of simulations.
        Their SNRs are computed against the noise curve, unless given in the curves.
    :param ylim: Limits of the y-axis, e.g. to make room for the legend above the spectra
    :param snr: Whether to print the SNR values in the legend
    :return: Power spectrum figure
    :raises ValueError: If no spectra or curves were given
    """
    spectra_list: list[PowerSpectrum] = [spectra] if isinstance(spectra, PowerSpectrum) else list(spectra)
    curves_list = list(curves)
    if not spectra_list and not curves_list:
        raise ValueError("Got no power spectra to plot.")
    # Whether the figure contains multiple spectra, which have to be distinguished from each other
    multiple = len(spectra_list) + len(curves_list) > 1

    noise = resolve_noise(noise)

    with rc_context(DEFAULT_RC_CONTEXT):
        # You can increase the font size by also setting these in rc_params:
        # "font.size": 16
        # "legend.fontsize": 14

        fig = Figure()
        ax = fig.add_subplot()

        ax.fill_between(noise.f, noise.noise, 1, alpha=0.3, label=r"LISA noise")

        def snr_suffix(snr_value: float) -> str:
            return f", SNR={as_latex(snr_value, math_mode=True)}" if snr else ""

        for curve in curves_list:
            snr_value = PowerSpectrum.snr(curve.f, curve.omgw0_h2, noise) if curve.snr is None else curve.snr
            ax.plot(
                curve.f, curve.omgw0_h2, color=curve.color, linestyle=curve.linestyle,
                label=curve.label + snr_suffix(snr_value)
            )

        for spectrum in spectra_list:
            pow_spec, snr_value = spectrum.power_spectrum(noise.f, noise=noise)
            # The engine is printed in the legend to tell the spectra apart.
            label = spectrum.SHORT_NAME
            color = spectrum.COLOR if multiple else ("k" if sw_only else "r")
            turb = not sw_only and isinstance(spectrum, CosWG20bpl)

            ax.plot(
                noise.f, pow_spec, color=color, linestyle=spectrum.LINESTYLE,
                # The components are named only when there are multiple components.
                label=(rf"{label}, $\mathcal{{P}}_\mathrm{{sw}}$" if turb else label) + snr_suffix(snr_value)
            )
            if turb:
                ax.plot(
                    noise.f, spectrum.power_spectrum_turb(noise.f),
                    color=color if multiple else "b",
                    linestyle=TURB_LINESTYLE if multiple else "-",
                    label=rf"{label}, $\mathcal{{P}}_\mathrm{{turb}}$"
                )
                ax.plot(
                    noise.f, spectrum.power_spectrum_full_conservative(noise.f),
                    color=color if multiple else "k",
                    linestyle=TOTAL_LINESTYLE if multiple else "-",
                    label=f"{label}, total"
                )

        ax.set_xlabel(r"$f\; \mathrm{(Hz)}$", fontsize=const.DEFAULT_LABEL_FONTSIZE)
        ax.set_ylabel(r"$h^2 \, \mathcal{P}_\mathrm{GW}(f)$", fontsize=const.DEFAULT_LABEL_FONTSIZE)
        ax.set_xlim(1e-5, 0.1)
        ax.set_ylim(*ylim)
        ax.set_yscale("log", nonpositive="clip")
        ax.set_xscale("log", nonpositive="clip")
        ax.legend(loc="upper right")

        # July 2023: No longer watermark with LISACosWG
        # # position bottom right
        # fig.text(0.95, 0.05, "LISACosWG",
        #          fontsize=50, color="gray",
        #          ha="right", va="bottom", alpha=0.4)

        txt = add_text(fig, watermark())
        if title is not None:
            # The title is put above the text, which is excluded from the layout,
            # and the figure is laid out again to make room for the title.
            ax.set_title(title, pad=title_pad(txt))
            fig.tight_layout()
    return fig


def main() -> None:
    """Write a power spectrum figure to stdout as an SVG."""
    parser = PTPlotParser(
        description="Writes a scalable vector graphic to stdout.",
        engines=True
    )
    args = parser.parse_args()
    spectra = [
        power_spectrum(
            v_wall=args.v_wall, alpha_n=args.alpha, beta_tilde=args.BetaoverH,
            T_star=args.Tstar, g_star=args.gstar,
            engine=engine
        )
        for engine in args.engine
    ]
    fig = power_spectrum_figure(spectra)
    print(fig_to_svg(fig).decode("utf-8"))


if __name__ == "__main__":
    main()
