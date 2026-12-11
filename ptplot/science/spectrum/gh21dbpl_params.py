r"""Spectral parameters of the double broken power law (DBPL) of Gowling & Hindmarsh (2021) on a grid."""

import dataclasses
import os

import numpy as np
from pttools.omgw0.const import H

from ptplot.science.const import DEFAULT_G_STAR
from ptplot.science.spectrum.gh21dbpl import GH21dbpl
from ptplot.science.spectrum.gh21dbpl_fit import SSM_DATA_PATH, SSM_FIT_PATH, cached_dbpl_fit
import ptplot.science.type_hints as th

__all__ = [
    "GH21dbplParams",
]


@dataclasses.dataclass(frozen=True, slots=True)
class GH21dbplParams:
    r"""Spectral parameters of the DBPL on a grid of $v_{\text{wall}}$ and $\alpha_n$.

    These are the parameters of :py:class:`ptplot.science.spectrum.gh21dbpl.GH21dbpl`,
    as in :gowling_2021:`\ ` eq. 2.18 and fig. 3.
    The 2D arrays are indexed as ``[alpha_n, v_wall]``.
    """

    #: $v_{\text{wall}}$, wall speeds of the grid
    v_walls: th.FloatArr1D
    #: $\alpha_n$, transition strengths of the grid
    alpha_ns: th.FloatArr1D
    #: $r_*$, Hubble-scaled mean bubble spacing
    r_star: float
    #: $T_*$, transition temperature
    T_star: float
    #: $g_*$, degrees of freedom
    g_star: float
    #: $h^2 \Omega_{p,0}$, peak value of the power spectrum today
    omega_p0_h2: th.FloatArr2D
    #: $f_{p,0}$, peak frequency today in Hz
    f_p0: th.FloatArr2D
    #: $r_b$, ratio of the break frequencies
    rb: th.FloatArr2D
    #: $b$, spectral slope between the breaks
    b: th.FloatArr2D

    @classmethod
    def compute(
            cls,
            v_walls: th.FloatArr1D | None = None,
            alpha_ns: th.FloatArr1D | None = None,
            r_star: float = 0.1,
            T_star: float = 100.,
            g_star: float = DEFAULT_G_STAR,
            data_path: str | os.PathLike[str] = SSM_DATA_PATH,
            fit_path: str | os.PathLike[str] = SSM_FIT_PATH) -> "GH21dbplParams":
        r"""Compute the spectral parameters on a grid.

        :param v_walls: $v_{\text{wall}}$, wall speeds. Defaults to the grid of the SSM fit.
        :param alpha_ns: $\alpha_n$, transition strengths. Defaults to the grid of the SSM fit.
        :param r_star: $r_*$, Hubble-scaled mean bubble spacing
        :param T_star: $T_*$, transition temperature
        :param g_star: $g_*$, degrees of freedom
        :param data_path: Path to the SSM spectra, see :py:func:`ptplot.science.spectrum.gh21dbpl_fit.cached_dbpl_fit`
        :param fit_path: Path to the cache file of the fit,
            see :py:func:`ptplot.science.spectrum.gh21dbpl_fit.cached_dbpl_fit`
        :return: The spectral parameters
        """
        fit = cached_dbpl_fit(data_path=data_path, fit_path=fit_path)
        v_walls = fit.v_walls if v_walls is None else v_walls
        alpha_ns = fit.alpha_ns if alpha_ns is None else alpha_ns
        shape = (alpha_ns.size, v_walls.size)
        omega_p0_h2 = np.empty(shape)
        f_p0 = np.empty(shape)
        rb = np.empty(shape)
        b = np.empty(shape)
        for i, alpha_n in enumerate(alpha_ns):
            for j, v_wall in enumerate(v_walls):
                spectrum = GH21dbpl(
                    v_wall=v_wall, alpha_n=alpha_n, r_star=r_star, T_star=T_star, g_star=g_star,
                    data_path=data_path, fit_path=fit_path
                )
                omega_p0_h2[i, j] = spectrum.omega_peak_h2()
                f_p0[i, j] = spectrum.f_peak()
                rb[i, j] = spectrum.rb
                b[i, j] = spectrum.b
        return cls(
            v_walls=v_walls, alpha_ns=alpha_ns, r_star=r_star, T_star=T_star, g_star=g_star,
            omega_p0_h2=omega_p0_h2, f_p0=f_p0, rb=rb, b=b
        )

    @property
    def omega_p0(self) -> th.FloatArr2D:
        r"""$\Omega_{p,0}$, peak value of the power spectrum today, with $h$ of :py:mod:`pttools.omgw0.const`."""
        return self.omega_p0_h2 / H**2
