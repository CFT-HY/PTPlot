r"""Double broken power law (DBPL) power spectrum of Gowling & Hindmarsh (2021).

The spectral parameters $\hat{\Omega}_p$, $z_b$, $z_p$ and $b$ of the DBPL are functions of
$v_{\text{wall}}$ and $\alpha_n$, which are interpolated from the fit of the DBPL to the Sound Shell Model (SSM) spectra
in :py:mod:`ptplot.science.spectrum.gh21dbpl_fit`.
"""

import os
import typing as tp

import numpy as np
from pttools.ssm import J_old
from pttools.ssm.suppression import GH21, Suppression, SuppressionMethod

from ptplot.science.const import CS0, DEFAULT_ADIABATIC_INDEX, DEFAULT_G_STAR, DEFAULT_T_STAR
from ptplot.science.noise import Noise
from ptplot.science.spectrum.coswg20 import DEFAULT_ZP, CosWG20
from ptplot.science.spectrum.engine import Engine
from ptplot.science.spectrum.gh21dbpl_fit import SSM_DATA_PATH, SSM_FIT_PATH, M, cached_dbpl_fit, m
from ptplot.science.spectrum.lifetime import JVersion
import ptplot.science.type_hints as th
from ptplot.science.type_hints import FloatOrArr

__all__ = [
    "GH21DBPL_J_VERSION",
    "GH21dbpl",
]


#: Version of $J$ of :gowling_2021:`\ ` eq. 2.7, 2.8, which is the default of :py:class:`GH21dbpl`.
GH21DBPL_J_VERSION: JVersion = JVersion.SQRT_NO_ADIABATIC_INDEX


class GH21dbpl(CosWG20):
    r"""
    Double broken power law (DBPL) power spectrum of Gowling & Hindmarsh (2021).

    $$\Omega_{\text{gw},0}(f) = F_{\text{gw},0} J \hat{\Omega}_p(v_{\text{wall}}, \alpha_n)
    \Sigma(v_{\text{wall}}, \alpha_n) M(s, r_b, b)$$
    :gowling_2021:`\ ` eq. 2.15, 2.18,
    where the spectral parameters $\hat{\Omega}_p$, $z_p$, $r_b = z_b / z_p$ and $b$
    are interpolated from the fit of the DBPL to the SSM spectra
    (:py:func:`ptplot.science.spectrum.gh21dbpl_fit.cached_dbpl_fit`),
    and $\Sigma$ is the kinetic energy suppression factor of :py:mod:`pttools.ssm.suppression`.

    By default, $\Sigma$ is that of :gowling_2021:`\ ` app. A, :py:data:`pttools.ssm.suppression.suppression.GH21`,
    but its extrapolation outside the convex hull of the data points differs from the article.
    This class extrapolates by using the nearest data point, whereas the original code of the article uses
    :py:attr:`pttools.ssm.suppression.suppression.SuppressionMethod.EXT_FILL`.

    The SSM fit covers $0.4 \leq v_{\text{wall}} \leq 0.9$ and $0.01 \leq \alpha_n \leq 0.5$.
    Outside this range the parameters at the closest edge of the grid are used.
    The version of the combined lifetime factor $J$ can be chosen with ``J_version``,
    see :py:class:`ptplot.science.spectrum.lifetime.JVersion`.

    With ``legacy=True``, this is the earlier DBPL of PTPlot, based on
    :hakkinen_ptplot:`\ `, :hakkinen_msc:`\ ` and :gw_pt_ssm:`\ `,
    which uses the $\tilde{\Omega}_\text{gw}$ normalization of :py:meth:`power_spectrum_common`
    with fixed $z_p$, $z_b$ and $b$ instead of the SSM fit.
    """

    COLOR = "green"
    ENGINE: tp.ClassVar[Engine] = Engine.GH21dbpl
    TABLE = f"spectra_{ENGINE}"
    NAME: tp.ClassVar[str] = "Gowling & Hindmarsh 2021 DBPL"
    SHORT_NAME: tp.ClassVar[str] = Engine.GH21dbpl.value

    OLD_J = True

    def __init__(
            self,
            # Primary parameters
            v_wall: float | None = None,
            alpha_n: float | None = None,
            beta_tilde: float | None = None,
            ubarf: float | None = None,
            r_star: float | None = None,
            T_star: float = DEFAULT_T_STAR,
            g_star: float = DEFAULT_G_STAR,
            # Additional parameters
            adiabatic_index: float = DEFAULT_ADIABATIC_INDEX,
            f_star0_factor: float = 1.,
            # Switches
            legacy_nucleation_cs_max: bool = False,
            legacy: bool = False,
            # Model-specific parameters
            zb: float | None = None,
            zp: float | None = None,
            b: float | None = None,
            suppression: Suppression = GH21,
            suppression_method: SuppressionMethod = SuppressionMethod.EXT_CONSTANT,
            data_path: str | os.PathLike[str] = SSM_DATA_PATH,
            fit_path: str | os.PathLike[str] = SSM_FIT_PATH,
            J_version: JVersion | None = None,
        ):
        r"""Create a DBPL power spectrum.

        :param legacy: Use the earlier DBPL of PTPlot instead of the SSM fit of :gowling_2021:`\ `
        :param zb: $z_b$, angular frequency of the lower break in units of the mean bubble separation.
            Defaults to the SSM fit, or to 1 with ``legacy``.
        :param zp: $z_p$, peak angular frequency in units of the mean bubble separation.
            Defaults to the SSM fit, or to :py:data:`ptplot.science.spectrum.coswg20.DEFAULT_ZP` with ``legacy``.
        :param b: $b$, spectral slope between the breaks. Defaults to the SSM fit, or to 1 with ``legacy``.
        :param suppression: Kinetic energy suppression data. Defaults to that of :gowling_2021:`\ `.
            Not used with ``legacy``.
        :param suppression_method: Kinetic energy suppression method. Not used with ``legacy``.
        :param data_path: Path to the SSM spectra, see :py:func:`ptplot.science.spectrum.gh21dbpl_fit.cached_dbpl_fit`.
            Not used with ``legacy``.
        :param fit_path: Path to the cache file of the fit,
            see :py:func:`ptplot.science.spectrum.gh21dbpl_fit.cached_dbpl_fit`.
            Not used with ``legacy``.
        :param J_version: Version of the combined lifetime factor $J$, see :py:meth:`J`.
            Defaults to :py:data:`GH21DBPL_J_VERSION` of :gowling_2021:`\ `,
            or to :py:attr:`ptplot.science.spectrum.lifetime.JVersion.SQRT` with ``legacy``.
        """
        #: Whether this is the earlier DBPL of PTPlot instead of the SSM fit of :gowling_2021:`\ `
        self.legacy: bool = legacy
        #: Version of the combined lifetime factor $J$, see :py:meth:`J`
        self.J_version: JVersion = (JVersion.SQRT if legacy else GH21DBPL_J_VERSION) \
            if J_version is None else JVersion(J_version)
        super().__init__(
            T_star=T_star, g_star=g_star, v_wall=v_wall,
            alpha_n=alpha_n, beta_tilde=beta_tilde,
            ubarf=ubarf, r_star=r_star,
            adiabatic_index=adiabatic_index,
            f_star0_factor=f_star0_factor,
            legacy_nucleation_cs_max=legacy_nucleation_cs_max,
            zp=DEFAULT_ZP if zp is None else zp,
        )
        #: $\hat{\Omega}_p$, peak value of the scale-free spectrum $\hat{\mathcal{P}}_\text{gw}$ of the SSM fit.
        #: NaN with ``legacy``.
        self.omega_p_hat: float = np.nan
        #: $\Sigma$, kinetic energy suppression factor. NaN with ``legacy``.
        self.suppression_factor: float = np.nan
        fit_b: float = 1.
        fit_zb: float = 1.
        if not legacy and np.isnan(self.alpha_n):
            # alpha_n is NaN if it cannot be computed from ubarf, e.g. if ubarf is beyond the maximum for v_wall,
            # see validate_alpha. The spectrum is then NaN, as for the other engines.
            fit_b = fit_zb = np.nan
            if zp is None:
                self.zp = np.nan
        elif not legacy:
            fit = cached_dbpl_fit(data_path=data_path, fit_path=fit_path)
            self.omega_p_hat, fit_zb, fit_zp, fit_b = fit.interpolate(
                v_wall=tp.cast(float, self.v_wall), alpha_n=self.alpha_n
            )
            if zp is None:
                self.zp = fit_zp
            self.suppression_factor = suppression.suppression(
                v_wall=tp.cast(float, self.v_wall), alpha_n=self.alpha_n, method=suppression_method
            )
        #: $b$, spectral slope between the breaks
        self.b: float = fit_b if b is None else b
        #: $z_b$, angular frequency of the lower break in units of the mean bubble separation
        self.zb: float = fit_zb if zb is None else zb

        #: Ratio of the two peaks in the spectrum, $r_b = \frac{f_b}{f_p} = \frac{z_b}{z_p}$, :gowling_2021:`\ ` p. 9
        self.rb: float = self.zb / self.zp

    def J(self, old: bool | None = None) -> float:
        r"""Combined lifetime factor $J$ of the version :py:attr:`J_version`.

        By default, this is that of :gowling_2021:`\ ` eq. 2.7, 2.8
        (:py:attr:`ptplot.science.spectrum.lifetime.JVersion.SQRT_NO_ADIABATIC_INDEX`),
        $$J = r_* \left(1 - \frac{1}{\sqrt{1 + 2x}} \right), \quad x = \frac{r_*}{\sqrt{K}}.$$
        This differs from :py:func:`pttools.ssm.scaling.J_old`
        (:py:attr:`ptplot.science.spectrum.lifetime.JVersion.SQRT`)
        by having $\sqrt{K}$ instead of $\sqrt{K / \Gamma}$ in $x$.
        With :py:attr:`ptplot.science.spectrum.lifetime.JVersion.SOURCE_LIFETIME_FACTOR`,
        this is :py:func:`pttools.ssm.scaling.J`
        with the effective source lifetime of the source lifetime factor, as for most engines.
        With ``old`` given, this is :py:meth:`PowerSpectrum.J`, regardless of :py:attr:`J_version`.

        :param old: Use :py:meth:`PowerSpectrum.J` with this ``old`` instead of :py:attr:`J_version`
        :return: $J$
        """
        if old is not None:
            return super().J(old=old)
        match self.J_version:
            case JVersion.SOURCE_LIFETIME_FACTOR:
                return super().J(old=False)
            case JVersion.SQRT:
                return super().J(old=True)
            case JVersion.SQRT_NO_ADIABATIC_INDEX:
                return J_old(r_star=self.r_star, K=self.kinetic_energy_fraction, adiabatic_index=1.)

    def m[T: FloatOrArr](self, b: T | None = None) -> T:
        r"""Compute the value $m$ used in the spectral shape function M(s).

        $$m = \frac{9 r_b^4 + b}{r_b^4 + 1}$$
        :gowling_2021:`\ ` eq. 2.17.
        With $b = 1$, this reduces to
        :gw_pt_ssm:`\ ` p. 22.

        :param b: $b$, spectral slope between the breaks. Defaults to :py:attr:`b`.
        """
        return tp.cast(T, m(rb=self.rb, b=self.b if b is None else b))

    def mu(self) -> float:
        r"""Prefactor $\mu(r_b)$ for the peak power of the GW power spectrum, computed exactly.

        This has not been implemented yet. Please use :py:meth:`mu_approx` instead.

        :raises NotImplementedError: Always
        """
        # Todo: implement the full mu integration to get rid of the 10 % error in the approximation.
        raise NotImplementedError

    def mu_approx(self) -> float:
        r"""Prefactor $\mu(r_b)$ for the peak power of the GW power spectrum.

        $$\mu(r_b) = \int_0^\infty \frac{ds}{s} M(s, r_b) \approx 4.78 - 6.27 r_b + 3.34 r_b^2$$
        This approximation is accurate to about 10 % over the relevant range $0 < r_b < 1$.
        :gw_pt_ssm:`\ ` eq. 5.8, 5.9

        This relates the peak power parameter $A_M$ to the total power parameter $\tilde{\Omega}_\text{gw}$.
        It is used only with ``legacy``.
        """
        return 4.78 - 6.27 * self.rb + 3.34 * self.rb**2

    def M(self, s: th.FloatOrArr, b: th.FloatOrArr | None = None) -> th.FloatOrArr:
        r"""Spectral shape of the GW power spectrum, see :py:func:`ptplot.science.spectrum.gh21dbpl_fit.M`.

        :param s: Frequency $s$ relative to the peak frequency
        :param b: $b$, spectral slope between the breaks. Defaults to :py:attr:`b`.
        :return: Spectral shape $M(s, r_b, b)$
        """
        return M(s=s, rb=self.rb, b=self.b if b is None else b)

    def omega_peak_h2(self) -> float:
        r"""$h^2 \Omega_{p,0}$, peak value of the power spectrum today.

        $$\Omega_{p,0} = F_{\text{gw},0} J \hat{\Omega}_p \Sigma$$
        :gowling_2021:`\ ` eq. 2.18.
        With ``legacy``, this is
        $$\Omega_{p,0} = \frac{3 F_{\text{gw},0} \Gamma^2 \bar{U}_f^4 \tilde{\Omega}_\text{gw} J}{\mu(r_b)}$$
        """
        if self.legacy:
            return self.power_spectrum_common() / self.mu_approx() * self.J()
        return tp.cast(float, self.F_gw0_h2()) * self.J() * self.omega_p_hat * self.suppression_factor

    def power_spectrum(
            self,
            f: th.FloatArr1D,
            noise: Noise | None = None,
            log_errors: bool = False) -> tuple[th.FloatArr1D, float]:  # noqa: ARG002
        r"""Calculate power spectrum from sound waves for a given frequency f using the double broken power-law ansatz.

        $$\Omega_\text{gw}^\text{fit} = F_{\text{gw},0} \Omega_p M(s, r_b, b)$$
        :gowling_2021:`\ ` eq. 2.15, with $\Omega_p$ of :py:meth:`omega_peak_h2`.

        $F_{\text{gw},0}$ depends on the value of $h$,
        which is why the result is multiplied by $h^2$ to get a quantity that is independent of $h$.
        """
        power_spectrum = tp.cast(th.FloatArr1D, self.omega_peak_h2() * self.M(s=self.s(f)))
        return self.snr_and_store(f, power_spectrum, noise)

    def validate_v_wall(self, v_wall: float | None, cs: float = CS0) -> float | None:
        r"""Validate $v_{\text{wall}}$, which is required for the SSM fit."""
        if not self.legacy and (v_wall is None or np.isnan(v_wall)):
            raise ValueError(f"{self.ENGINE.name} requires v_wall to be set unless legacy=True. Got v_wall={v_wall}.")
        return super().validate_v_wall(v_wall=v_wall, cs=cs)
