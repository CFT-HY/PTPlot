"""Tests for the power spectrum figure."""

from django.test import TestCase
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from matplotlib.lines import Line2D
import numpy as np
from pttools.math import as_latex
import pytest

from ptplot.science import const
from ptplot.science.noise import resolve_noise
from ptplot.science.plot.ps import YLIM, SpectrumCurve, power_spectrum_figure
from ptplot.science.spectrum import (
    CosWG20bpl,
    CosWG24bpl,
    CosWG24dbpl,
    GH21dbpl,
    PowerSpectrum,
)

#: Engines that are quick enough to be drawn in the tests. The SSM is excluded, as it's slow.
SPECTRUM_CLASSES: tuple[type[PowerSpectrum], ...] = (
    CosWG20bpl, CosWG24bpl, GH21dbpl, CosWG24dbpl
)


def spectra() -> list[PowerSpectrum]:
    """Create one power spectrum of each engine that is tested."""
    return [
        spectrum_class.cached(
            v_wall=const.DEFAULT_V_WALL, alpha_n=const.DEFAULT_ALPHA_N, beta_tilde=const.DEFAULT_BETA_TILDE
        )
        for spectrum_class in SPECTRUM_CLASSES
    ]


def labels(fig: Figure, strip_snr: bool = True) -> list[str]:
    """Get the legend labels of the curves of a figure.

    :param fig: Figure
    :param strip_snr: Remove the SNR values from the labels, as they depend on the spectra
    :return: Legend labels
    """
    return [
        label.split(", SNR=")[0] if strip_snr else label
        for label in (
            str(line.get_label())
            for line in fig.get_axes()[0].get_children()
            if isinstance(line, Line2D)
        )
        # Matplotlib marks the artists that are excluded from the legend with an underscore.
        if not label.startswith("_")
    ]


class PowerSpectrumFigureTest(TestCase):
    """Tests for :func:`ptplot.science.plot.ps.power_spectrum_figure`."""

    @staticmethod
    def test_single() -> None:
        """A single spectrum should be drawn with its engine in the legend."""
        spectrum = spectra()[0]
        fig = power_spectrum_figure(spectrum)
        assert labels(fig) == [spectrum.SHORT_NAME]

    @staticmethod
    def test_multiple() -> None:
        """Each of the spectra should be drawn with its own color and engine in the legend."""
        spectra_list = spectra()
        fig = power_spectrum_figure(spectra_list)
        ax = fig.get_axes()[0]
        assert labels(fig) == [
            spectrum.SHORT_NAME for spectrum in spectra_list
        ]
        assert [line.get_color() for line in ax.get_lines()] == [
            spectrum.COLOR for spectrum in spectra_list
        ]

    @staticmethod
    def test_title() -> None:
        """The title should be drawn above the axes and the text, and fit in the figure."""
        title = "Test title"
        fig = power_spectrum_figure(spectra(), title=title)
        ax = fig.get_axes()[0]
        assert ax.get_title() == title
        renderer = FigureCanvasAgg(fig).get_renderer()
        title_extent = ax.title.get_window_extent(renderer)
        text_extent = ax.texts[0].get_window_extent(renderer)
        assert title_extent.y0 >= text_extent.y1
        assert title_extent.y1 <= fig.bbox.y1

    @staticmethod
    def test_no_title() -> None:
        """There should be no title by default."""
        assert power_spectrum_figure(spectra()).get_axes()[0].get_title() == ""

    @staticmethod
    def test_multiple_with_turbulence() -> None:
        """Each component of each spectrum should be drawn with its engine in the legend."""
        spectra_list = spectra()
        fig = power_spectrum_figure(spectra_list, sw_only=False)
        # Only the BPL has turbulence curves, and therefore only its components are named.
        assert labels(fig) == [
            rf"{CosWG20bpl.SHORT_NAME}, $\mathcal{{P}}_\mathrm{{sw}}$",
            rf"{CosWG20bpl.SHORT_NAME}, $\mathcal{{P}}_\mathrm{{turb}}$",
            f"{CosWG20bpl.SHORT_NAME}, total",
        ] + [spectrum.SHORT_NAME for spectrum in spectra_list[1:]]

    @staticmethod
    def test_no_spectra() -> None:
        """Drawing without spectra should fail with a clear error."""
        with pytest.raises(ValueError, match="no power spectra"):
            power_spectrum_figure([])
        with pytest.raises(ValueError, match="no power spectra"):
            power_spectrum_figure([], curves=[])

    @staticmethod
    def test_curves() -> None:
        """The precomputed curves should be drawn before the spectra, with their SNRs in the legend."""
        spectra_list = spectra()
        spectrum = spectra_list[0]
        noise = resolve_noise(None)
        omgw0_h2, snr = spectrum.power_spectrum(noise.f, noise=noise)
        curves = [
            SpectrumCurve(f=noise.f, omgw0_h2=omgw0_h2, label="Curve 1"),
            SpectrumCurve(f=noise.f, omgw0_h2=omgw0_h2 / 2, label="Curve 2", color="red", linestyle="--"),
        ]
        fig = power_spectrum_figure(spectra_list, curves=curves)
        assert labels(fig) == ["Curve 1", "Curve 2"] + [
            spectrum.SHORT_NAME for spectrum in spectra_list
        ]
        lines = fig.get_axes()[0].get_lines()
        np.testing.assert_array_equal(lines[1].get_ydata(), omgw0_h2 / 2)
        assert (lines[1].get_color(), lines[1].get_linestyle()) == ("red", "--")
        # The SNR of the first curve is that of the spectrum, and the SNR scales linearly with the spectrum.
        snr_labels = [label.split(", SNR=")[1] for label in labels(fig, strip_snr=False)[:2]]
        assert snr_labels == [as_latex(snr, math_mode=True), as_latex(snr / 2, math_mode=True)]

    @staticmethod
    def test_curves_snr_given() -> None:
        """The SNR of a curve should not be recomputed if it's given."""
        noise = resolve_noise(None)
        fig = power_spectrum_figure([], curves=[SpectrumCurve(f=noise.f, omgw0_h2=noise.noise, label="C", snr=12.)])
        assert labels(fig, strip_snr=False) == [f"C, SNR={as_latex(12., math_mode=True)}"]

    @staticmethod
    def test_no_snr() -> None:
        """The SNR values can be left out of the legend."""
        spectra_list = spectra()
        noise = resolve_noise(None)
        curve = SpectrumCurve(f=noise.f, omgw0_h2=noise.noise, label="Curve")
        fig = power_spectrum_figure(spectra_list, curves=[curve], snr=False)
        assert labels(fig, strip_snr=False) == ["Curve"] + [spectrum.SHORT_NAME for spectrum in spectra_list]
        fig = power_spectrum_figure(spectra_list, sw_only=False, snr=False)
        assert all("SNR" not in label for label in labels(fig, strip_snr=False))

    @staticmethod
    def test_curves_only() -> None:
        """A figure can contain only precomputed curves."""
        noise = resolve_noise(None)
        fig = power_spectrum_figure([], curves=[SpectrumCurve(f=noise.f, omgw0_h2=noise.noise, label="Curve")])
        assert labels(fig) == ["Curve"]

    @staticmethod
    def test_ylim() -> None:
        """The limits of the y-axis can be changed."""
        assert power_spectrum_figure(spectra()).get_axes()[0].get_ylim() == pytest.approx(YLIM)
        ylim = (1e-20, 1e-5)
        assert power_spectrum_figure(spectra(), ylim=ylim).get_axes()[0].get_ylim() == pytest.approx(ylim)
