"""Versions of the combined lifetime factor $J$ of the GW power spectra."""

import enum

__all__ = [
    "JVersion",
]


@enum.unique
class JVersion(enum.StrEnum):
    r"""Versions of the combined lifetime factor $J \equiv r_* \mathcal{H}_* \eta_\text{v}$.

    These are the versions of $J$ of :py:class:`ptplot.science.spectrum.gh21dbpl.GH21dbpl`.
    The versions differ in how long the source of the GWs is assumed to last.
    See :py:meth:`ptplot.science.spectrum.gh21dbpl.GH21dbpl.J`.
    """

    #: $J = r_* \mathcal{H}_* \eta_\text{v}$ with the effective source lifetime $\mathcal{H}_* \eta_\text{v}$
    #: of the source lifetime factor :py:meth:`ptplot.science.spectrum.base.PowerSpectrum.source_lifetime_factor`,
    #: see :py:func:`pttools.ssm.scaling.J`.
    #: This is the $J$ of most engines, see :py:meth:`ptplot.science.spectrum.base.PowerSpectrum.J`.
    SOURCE_LIFETIME_FACTOR = "source_lifetime_factor"
    #: $J = r_* \left(1 - \frac{1}{\sqrt{1 + 2x}} \right)$ with $x = \frac{r_*}{\sqrt{K / \Gamma}}$,
    #: see :py:func:`pttools.ssm.scaling.J_old`.
    #: This is the $J$ of the ``legacy`` version of :py:class:`ptplot.science.spectrum.gh21dbpl.GH21dbpl`.
    SQRT = "sqrt"
    #: $J = r_* \left(1 - \frac{1}{\sqrt{1 + 2x}} \right)$ with $x = \frac{r_*}{\sqrt{K}}$,
    #: :gowling_2021:`\ ` eq. 2.7, 2.8.
    #: This is the default $J$ of :py:class:`ptplot.science.spectrum.gh21dbpl.GH21dbpl`.
    SQRT_NO_ADIABATIC_INDEX = "sqrt_no_adiabatic_index"

    @property
    def label(self) -> str:
        """Label of the version as LaTeX math, e.g. for figure titles."""
        match self:
            case JVersion.SOURCE_LIFETIME_FACTOR:
                return r"$J = r_* \mathcal{H}_* \eta_\mathrm{v}$"
            case JVersion.SQRT:
                return r"$J$ with $x = r_* / \sqrt{K / \Gamma}$"
            case JVersion.SQRT_NO_ADIABATIC_INDEX:
                return r"$J$ with $x = r_* / \sqrt{K}$"
