"""Double broken power law (DBPL) tests (2021 version)."""

import os
from pathlib import Path
import tempfile
import unittest
import warnings

import numpy as np
from numpy.lib.npyio import NpzFile
from pttools.omgw0.const import H
from pttools.ssm.suppression import DEFAULT_SUPPRESSION, SuppressionMethod
import pytest

from ptplot import PTPLOT_DIR
from ptplot.science.spectrum import Engine, power_spectrum
from ptplot.science.spectrum.base import PowerSpectrum
from ptplot.science.spectrum.gh21dbpl import GH21DBPL_J_VERSION, GH21dbpl
from ptplot.science.spectrum.gh21dbpl_fit import (
    SSM_DATA_PATH,
    GH21dbplFit,
    M,
    cached_dbpl_fit,
    data_key,
    data_points,
    delta2,
)
from ptplot.science.spectrum.gh21dbpl_params import GH21dbplParams
from ptplot.science.spectrum.lifetime import JVersion
import ptplot.science.type_hints as th
from ptplot.tests.spectrum.coswg20 import PowerSpectrumBaseCase2020

#: Environment variable that overrides the location of the ``fisher_analysis`` repository of :gowling_2021:`\ `
FISHER_ANALYSIS_ENV: str = "PTPLOT_FISHER_ANALYSIS_DIR"
#: Location of the ``fisher_analysis`` repository, by default ``../fisher_analysis`` relative to this repository
FISHER_ANALYSIS_DIR: Path = Path(os.environ.get(FISHER_ANALYSIS_ENV, PTPLOT_DIR.parents[1] / "fisher_analysis"))
#: DBPL fit of the JCAP version (v2) of :gowling_2021:`\ `, which has $\delta_\mathcal{P}^2$ of eq. B.1
FISHER_FIT_V2_PATH: Path = \
    FISHER_ANALYSIS_DIR / "original_data" / "fit_comparision" \
    / "fit_dbl_brkn_4_pgw16_11_20_params50_51_log_alpha_vw_correction.npz"
#: DBPL fit of the arXiv version (v1) of :gowling_2021:`\ `.
#: This is identical to ``original_data/fit_comparision/fit_dbl_brkn_4_pgw16_11_20_params50_51_log_alpha_vw.npz``.
FISHER_FIT_V1_PATH: Path = \
    FISHER_ANALYSIS_DIR / "parameter_dependence" / "fit_dbl_brkn_4_pgw16_11_20_params50_51_log_alpha_vw.npz"
#: Whether the DBPL fits of the ``fisher_analysis`` repository were found
HAVE_FISHER_FITS: bool = FISHER_FIT_V1_PATH.is_file() and FISHER_FIT_V2_PATH.is_file()
FISHER_NOT_FOUND_MESSAGE: str = \
    f"The fisher_analysis repository was not found in {FISHER_ANALYSIS_DIR}. Set {FISHER_ANALYSIS_ENV} to its location."
#: Relative tolerance for comparing the fits of the ``fisher_analysis`` repository and of PTPlot.
#: The fits differ by up to about $2 \cdot 10^{-4}$ (in $b$)
#: due to the convergence of :py:func:`scipy.optimize.curve_fit`.
FISHER_FIT_RTOL: float = 1e-3

#: Best-fit $\hat{\Omega}_p$, $z_b$, $z_p$, $b$ and $\delta_\mathcal{P}^2$ of :gowling_2021:`\ ` at the grid indices
#: ``[alpha_n, v_wall]``, from ``fit_dbl_brkn_4_pgw16_11_20_params50_51_log_alpha_vw_correction.npz``
#: of the ``fisher_analysis`` repository of :gowling_2021:`\ `, i.e. the fit of the JCAP version (v2) of the article.
GOWLING_FIT: dict[tuple[int, int], tuple[float, ...]] = {
    (0, 0): (
        5.2828694423021445e-09, 1.1656667399929075, 3.1763165163571916, 0.7626226299312603, 0.0032512257168008252
    ),
    (20, 25): (
        9.458890564612797e-07, 1.3819073805435742, 27.043578172105484, 0.5306149024642237, 0.009422704599236963
    ),
    (30, 10): (
        3.1976474541843646e-05, 1.2529181934052616, 5.187119183142538, 0.7619822335529763, 0.0030340173527730065
    ),
    (49, 50): (
        0.00044175567406300073, 1.512222010168032, 3.8199433411316304, -0.12858555199189156, 0.03192396535369428
    ),
}


class DBPL2021Test(PowerSpectrumBaseCase2020[GH21dbpl], unittest.TestCase):
    """Tests for the double broken power law (DBPL) power spectrum of 2021."""

    SPECTRUM_CLASS = GH21dbpl
    # Within the range of the SSM fit
    V_WALL = 0.6

    @staticmethod
    def test_data_key() -> None:
        """The keys should be those of the data file."""
        with np.load(SSM_DATA_PATH) as data:
            assert data_key(data["vw_list"][0], data["alpha_list"][0]) == "vw0_4al0_01"
            assert data_key(data["vw_list"][1], data["alpha_list"][0]) == "vw0_41000000000000003al0_01"
            assert data_key(data["vw_list"][1], data["alpha_list"][0]) in data.files

    @staticmethod
    def test_data_points() -> None:
        """The data file should have a spectrum for each point of the grid, and the points should be in it."""
        with np.load(SSM_DATA_PATH) as data:
            v_walls, alpha_ns = data_points(data)
            assert v_walls.size == alpha_ns.size == data["vw_list"].size * data["alpha_list"].size
            assert set(v_walls) == set(data["vw_list"])
            assert set(alpha_ns) == set(data["alpha_list"])

    @staticmethod
    def test_delta2() -> None:
        r"""A constant relative deviation $\epsilon$ should give $\epsilon^2 \ln(z_{\text{max}} / z_{\text{min}})$."""
        z = np.logspace(0, 2, 51)
        p_ssm = z**3 / (1 + z**7)
        assert delta2(z=z, p_fit=p_ssm, p_ssm=p_ssm) == 0
        assert delta2(z=z, p_fit=1.1 * p_ssm, p_ssm=p_ssm) == pytest.approx(0.1**2 * np.log(100), rel=1e-12)

    def test_fit_gowling(self) -> None:
        r"""The SSM fit should reproduce the fit of :gowling_2021:`\ `."""
        fit = cached_dbpl_fit()
        for (i, j), (omp, zb, zp, b, delta2_ref) in GOWLING_FIT.items():
            assert fit.omega_p_hat[i, j] == pytest.approx(omp, rel=1e-3)
            assert fit.zb[i, j] == pytest.approx(zb, rel=1e-3)
            assert fit.zp[i, j] == pytest.approx(zp, rel=1e-3)
            assert fit.b[i, j] == pytest.approx(b, rel=1e-3)
            assert fit.delta2[i, j] == pytest.approx(delta2_ref, rel=1e-3)

    def test_fit_quality(self) -> None:
        r"""The DBPL should fit the SSM well, :gowling_2021:`\ ` fig. 11."""
        assert np.median(cached_dbpl_fit().delta2) < 0.05  # noqa: PLR2004

    @staticmethod
    def test_fit_cache() -> None:
        """The fit should be stored in and loaded from the cache file without changes."""
        with tempfile.TemporaryDirectory() as tmp_dir, np.load(SSM_DATA_PATH) as data:
            v_walls = data["vw_list"][:2]
            alpha_ns = data["alpha_list"][:3]
            spectra = {data_key(v_wall, alpha_n): data[data_key(v_wall, alpha_n)]
                       for v_wall in v_walls for alpha_n in alpha_ns}
            data_path = Path(tmp_dir) / "ssm.npz"
            fit_path = Path(tmp_dir) / "fit.npz"
            np.savez(data_path, vw_list=v_walls, alpha_list=alpha_ns, zs=data["zs"], **spectra)
            fit = cached_dbpl_fit(data_path=data_path, fit_path=fit_path)
            with np.load(fit_path) as cache:
                loaded = GH21dbplFit(alpha_ns=cache["alpha_ns"], v_walls=cache["v_walls"], values=cache["values"])
        assert fit.values.shape == (alpha_ns.size, v_walls.size, len(GH21dbplFit.PARAMETERS))
        np.testing.assert_array_equal(loaded.alpha_ns, fit.alpha_ns)
        np.testing.assert_array_equal(loaded.v_walls, fit.v_walls)
        np.testing.assert_array_equal(loaded.values, fit.values)

    def test_interpolate_grid_point(self) -> None:
        """The interpolation should reproduce the fit at the grid points."""
        fit = cached_dbpl_fit()
        i, j = 20, 25
        assert fit.interpolate(v_wall=fit.v_walls[j], alpha_n=fit.alpha_ns[i]) == pytest.approx(
            (fit.omega_p_hat[i, j], fit.zb[i, j], fit.zp[i, j], fit.b[i, j]), rel=1e-12
        )

    def test_interpolate_outside(self) -> None:
        """Points outside the grid should give a warning and use the closest edge."""
        fit = cached_dbpl_fit()
        with self.assertLogs("ptplot.science.spectrum.gh21dbpl_fit", level="WARNING") as logs:
            outside = fit.interpolate(v_wall=0.3, alpha_n=1.)
        assert any("outside the grid" in message for message in logs.output)
        assert outside == pytest.approx(fit.interpolate(v_wall=fit.v_walls[0], alpha_n=fit.alpha_ns[-1]))

    def test_J(self) -> None:
        r"""$J$ should be that of :gowling_2021:`\ ` eq. 2.7, 2.8."""
        # K from calc_ke_frac(0.6, 0.1) of Ke_frac.py of the fisher_analysis repository
        K = 0.03690783215418014
        spectrum = GH21dbpl(v_wall=0.6, alpha_n=0.1, r_star=0.1)
        assert spectrum.kinetic_energy_fraction == pytest.approx(K, rel=1e-12)
        assert spectrum.J() == pytest.approx(0.1 * (1 - (1 + 2 * 0.1 / np.sqrt(K))**-0.5), rel=1e-12)

    def test_J_versions(self) -> None:
        r"""Each version of $J$ should have its own equation, and the default should be that of :gowling_2021:`\ `.

        The reference value of :py:attr:`JVersion.SOURCE_LIFETIME_FACTOR` is the output of the code
        when the versions were added.
        """
        K = 0.03690783215418014
        r_star = 0.1
        spectra = {
            version: GH21dbpl(v_wall=0.6, alpha_n=0.1, r_star=r_star, J_version=version) for version in JVersion
        }
        default = GH21dbpl(v_wall=0.6, alpha_n=0.1, r_star=r_star)
        assert default.J_version == GH21DBPL_J_VERSION == JVersion.SQRT_NO_ADIABATIC_INDEX
        assert default.J() == spectra[JVersion.SQRT_NO_ADIABATIC_INDEX].J()

        adiabatic_index = spectra[JVersion.SQRT].adiabatic_index
        assert adiabatic_index == pytest.approx(4 / 3, rel=1e-14)
        assert spectra[JVersion.SQRT].J() == pytest.approx(
            r_star * (1 - (1 + 2 * r_star / np.sqrt(K / adiabatic_index))**-0.5), rel=1e-12
        )
        assert spectra[JVersion.SQRT].J() == pytest.approx(PowerSpectrum.J(default, old=True), rel=1e-14)

        lifetime = spectra[JVersion.SOURCE_LIFETIME_FACTOR]
        assert lifetime.J() == pytest.approx(r_star * lifetime.H_star_eta_v, rel=1e-14)
        assert lifetime.J() == pytest.approx(PowerSpectrum.J(default, old=False), rel=1e-14)
        assert lifetime.J() == pytest.approx(0.037540961642673926, rel=1e-12)

        # The peak amplitude, and therefore the whole spectrum, scales with J.
        f = np.array([1e-4, 1e-3, 1e-2])
        for spectrum in spectra.values():
            assert spectrum.omega_peak_h2() == pytest.approx(
                default.omega_peak_h2() * spectrum.J() / default.J(), rel=1e-12
            )
            np.testing.assert_allclose(
                spectrum.power_spectrum(f)[0], default.power_spectrum(f)[0] * spectrum.J() / default.J(), rtol=1e-12
            )
        # The version can be given as a string, and through power_spectrum() of ptplot.science.spectrum.create.
        created = power_spectrum(v_wall=0.6, alpha_n=0.1, r_star=r_star, engine=Engine.GH21dbpl, J_version="sqrt")
        assert isinstance(created, GH21dbpl)
        assert created.J_version == JVersion.SQRT
        assert created.J() == spectra[JVersion.SQRT].J()

    @staticmethod
    def test_J_version_legacy() -> None:
        """The legacy version should default to the earlier J, and the argument old should override the version."""
        spectrum = GH21dbpl(v_wall=0.6, alpha_n=0.1, r_star=0.1, legacy=True)
        assert spectrum.J_version == JVersion.SQRT
        assert spectrum.J() == pytest.approx(PowerSpectrum.J(spectrum, old=True), rel=1e-14)
        default = GH21dbpl(v_wall=0.6, alpha_n=0.1, r_star=0.1)
        assert default.J(old=False) == pytest.approx(PowerSpectrum.J(default, old=False), rel=1e-14)

    @staticmethod
    def test_J_version_labels() -> None:
        """Each version should have a distinct label."""
        labels = [version.label for version in JVersion]
        assert len(set(labels)) == len(labels)

    def test_legacy(self) -> None:
        """The legacy version should reproduce the earlier PTPlot version."""
        spectrum = GH21dbpl.cached(
            T_star=100, g_star=100, v_wall=0.7, alpha_n=0.2, r_star=0.1, zb=2.0, zp=20., legacy=True
        )
        assert spectrum.power_spectrum(np.array([1e-4, 1e-3, 1e-2]))[0] == pytest.approx(
            [8.698178327992318e-12, 2.0494010535202413e-11, 1.2769992262503812e-14], rel=1e-12
        )

    def test_M_peak(self) -> None:
        r"""$M(s)$ should have its maximum $M(1) = 1$ at $s = 1$ for $r_b < 1$, :gowling_2021:`\ ` p. 9."""
        s = np.logspace(-2, 2, 4001)
        for rb, b in ((0.1, 1.), (0.5, 0.5), (0.9, -0.5)):
            assert M(s=1., rb=rb, b=b) == pytest.approx(1, rel=1e-14)
            assert s[np.argmax(M(s=s, rb=rb, b=b))] == pytest.approx(1, rel=1e-12)

    def test_omega_peak(self) -> None:
        r"""The spectrum should peak at $f_p$ with the value $\Omega_{p,0}$, :gowling_2021:`\ ` eq. 2.18."""
        spectrum = self.spectrum
        assert spectrum.omega_peak_h2() == pytest.approx(
            spectrum.F_gw0_h2() * spectrum.J() * spectrum.omega_p_hat * spectrum.suppression_factor, rel=1e-14
        )
        f_peak = spectrum.f_peak()
        power, _ = spectrum.power_spectrum(np.array([f_peak]))
        assert power[0] == pytest.approx(spectrum.omega_peak_h2(), rel=1e-12)

    def test_params(self) -> None:
        """The parameters on a grid should be those of the individual spectra."""
        v_walls = np.array([0.5, 0.7])
        alpha_ns = np.array([0.05, 0.1, 0.2])
        params = GH21dbplParams.compute(v_walls=v_walls, alpha_ns=alpha_ns, r_star=0.1, T_star=100, g_star=100)
        assert params.omega_p0_h2.shape == (alpha_ns.size, v_walls.size)
        spectrum = GH21dbpl(v_wall=0.7, alpha_n=0.1, r_star=0.1, T_star=100, g_star=100)
        assert params.omega_p0_h2[1, 1] == pytest.approx(spectrum.omega_peak_h2(), rel=1e-14)
        assert params.omega_p0[1, 1] == pytest.approx(spectrum.omega_peak_h2() / H**2, rel=1e-14)
        assert params.f_p0[1, 1] == pytest.approx(spectrum.f_peak(), rel=1e-14)
        assert params.rb[1, 1] == pytest.approx(spectrum.rb, rel=1e-14)
        assert params.b[1, 1] == pytest.approx(spectrum.b, rel=1e-14)

    def test_params_paths(self) -> None:
        """The parameters should be computable with the SSM spectra and the fit cache in the given paths."""
        i_alphas, j_v_walls = [10, 30], [5, 40]
        default = cached_dbpl_fit()
        with tempfile.TemporaryDirectory() as tmp_dir, np.load(SSM_DATA_PATH) as data:
            v_walls = data["vw_list"][j_v_walls]
            alpha_ns = data["alpha_list"][i_alphas]
            keys = [data_key(v_wall, alpha_n) for v_wall in v_walls for alpha_n in alpha_ns]
            spectra = {key: data[key] for key in keys}
            data_path = Path(tmp_dir) / "ssm.npz"
            fit_path = Path(tmp_dir) / "fit.npz"
            np.savez(data_path, vw_list=v_walls, alpha_list=alpha_ns, zs=data["zs"], **spectra)
            params = GH21dbplParams.compute(r_star=0.1, data_path=str(data_path), fit_path=fit_path)
            assert fit_path.is_file()
            fit = cached_dbpl_fit(data_path=data_path, fit_path=fit_path)
        np.testing.assert_array_equal(params.v_walls, v_walls)
        np.testing.assert_array_equal(params.alpha_ns, alpha_ns)
        # The fits agree only to the convergence tolerance of the fit.
        ix = np.ix_(i_alphas, j_v_walls)
        np.testing.assert_allclose(fit.omega_p_hat, default.omega_p_hat[ix], rtol=1e-6)
        np.testing.assert_allclose(fit.b, default.b[ix], rtol=1e-6)
        np.testing.assert_allclose(params.rb, default.rb[ix], rtol=1e-6)

    @staticmethod
    def test_suppression_gowling() -> None:
        r"""The default $\Sigma$ should be that of the original code of :gowling_2021:`\ ` within the data.

        The reference values are from ``get_high_alpha_suppression_factor`` of ``gwtools.py``
        of the original code of the article, as in the tests of :py:data:`pttools.ssm.suppression.suppression.GH21`.
        The point $v_{\text{wall}} = 0.4, \alpha_n = 0.01$ is outside the convex hull of the data points.
        The original code gives it the fill value, which is reproduced with
        :py:attr:`pttools.ssm.suppression.suppression.SuppressionMethod.EXT_FILL`,
        whereas by default it gets the value of the nearest data point.
        """
        for v_wall, alpha_n, ref in ((0.6, 0.1, 1.1193362973), (0.85, 0.3, 0.7019962364), (0.4, 0.01, 0.559299)):
            spectrum = GH21dbpl(v_wall=v_wall, alpha_n=alpha_n, r_star=0.1)
            assert spectrum.suppression_factor == pytest.approx(ref, rel=1e-9)
        spectrum = GH21dbpl(v_wall=0.4, alpha_n=0.01, r_star=0.1, suppression_method=SuppressionMethod.EXT_FILL)
        assert spectrum.suppression_factor == pytest.approx(0.497138, rel=1e-9)

    @staticmethod
    def test_suppression_pttools() -> None:
        r"""The default suppression of PTtools should be usable instead of that of :gowling_2021:`\ `.

        $\Omega_{p,0}$ should be proportional to $\Sigma$.
        """
        spectrum = GH21dbpl(v_wall=0.6, alpha_n=0.1, r_star=0.1)
        spectrum_pttools = GH21dbpl(
            v_wall=0.6, alpha_n=0.1, r_star=0.1,
            suppression=DEFAULT_SUPPRESSION, suppression_method=SuppressionMethod.EXT_CONSTANT
        )
        assert spectrum_pttools.suppression_factor == pytest.approx(
            DEFAULT_SUPPRESSION.suppression(v_wall=0.6, alpha_n=0.1, method=SuppressionMethod.EXT_CONSTANT), rel=1e-14
        )
        assert spectrum_pttools.omega_peak_h2() / spectrum.omega_peak_h2() == pytest.approx(
            spectrum_pttools.suppression_factor / spectrum.suppression_factor, rel=1e-14
        )

    def test_ubarf_without_alpha(self) -> None:
        r"""A $\bar{U}_f$ that no $\alpha_n$ gives should result in a NaN spectrum without errors or warnings.

        For $v_\text{wall} = 0.95$, $\bar{U}_f < 0.87$ for all $\alpha_n$.
        """
        with warnings.catch_warnings():
            warnings.simplefilter("error", UserWarning)
            spectrum = GH21dbpl(v_wall=0.95, ubarf=0.9, r_star=0.1)
        assert np.isnan(spectrum.alpha_n)
        assert all(np.isnan((spectrum.omega_p_hat, spectrum.suppression_factor, spectrum.zp, spectrum.zb, spectrum.b)))
        omgw0_h2, snr = spectrum.power_spectrum(np.logspace(-5, -1, 10))
        assert np.all(np.isnan(omgw0_h2))
        assert np.isnan(snr)

    def test_requires_v_wall(self) -> None:
        r"""The SSM fit requires $v_{\text{wall}}$."""
        with pytest.raises(ValueError, match="requires v_wall"):
            GH21dbpl(alpha_n=0.1, r_star=0.1)


@unittest.skipUnless(HAVE_FISHER_FITS, FISHER_NOT_FOUND_MESSAGE)
class FisherAnalysisFitTest(unittest.TestCase):
    r"""Comparison of the DBPL fit of PTPlot to that of the ``fisher_analysis`` repository of :gowling_2021:`\ `.

    The fit of PTPlot is :py:func:`ptplot.science.spectrum.gh21dbpl_fit.cached_dbpl_fit`.
    The fits are of the same SSM spectra :py:data:`ptplot.science.spectrum.gh21dbpl_fit.SSM_DATA_PATH`
    with the same model and settings, but the arXiv version (v1) and the JCAP version (v2)
    of the article have a different measure of the fit quality,
    see :py:func:`ptplot.science.spectrum.gh21dbpl_fit.delta2`.
    """

    @staticmethod
    def params(data: NpzFile) -> th.FloatArr3D:
        r"""$\hat{\Omega}_p$, $z_b$, $z_p$ and $b$ of a fit file, indexed as ``[alpha_n, v_wall, parameter]``."""
        return data["fit_params"]

    def test_fit_v2(self) -> None:
        r"""The parameters and $\delta_\mathcal{P}^2$ should be those of the JCAP version (v2) of the article."""
        fit = cached_dbpl_fit()
        with np.load(FISHER_FIT_V2_PATH) as data:
            params, rcs = self.params(data), data["rcs"]
        assert params.shape == (fit.alpha_ns.size, fit.v_walls.size, 4)
        for k, name in enumerate(("omega_p_hat", "zb", "zp", "b")):
            with self.subTest(name=name):
                np.testing.assert_allclose(getattr(fit, name), params[..., k], rtol=FISHER_FIT_RTOL)
        np.testing.assert_allclose(fit.delta2, rcs, rtol=FISHER_FIT_RTOL)

    def test_fit_v1(self) -> None:
        r"""The parameters should be those of the arXiv version (v1) of the article.

        The measure of the fit quality of v1 is not $\delta_\mathcal{P}^2$ of eq. B.1.
        The fit quality of v1 is $\frac{1}{N} \int dz \left( \frac{\hat{\mathcal{P}}_\text{gw}^\text{fit}(z)
        - \hat{\mathcal{P}}_\text{gw}^\text{ssm}(z)}{\hat{\mathcal{P}}_\text{gw}^\text{ssm}(z)} \right)^2$
        over the $N$ fitted points, which is reproduced here from the fit parameters of v1.
        """
        fit = cached_dbpl_fit()
        with np.load(FISHER_FIT_V1_PATH) as data:
            params, rcs = self.params(data), data["rcs"]
        for k, name in enumerate(("omega_p_hat", "zb", "zp", "b")):
            with self.subTest(name=name):
                np.testing.assert_allclose(getattr(fit, name), params[..., k], rtol=FISHER_FIT_RTOL)

        rcs_v1 = np.empty_like(rcs)
        with np.load(SSM_DATA_PATH) as data:
            z = data["zs"]
            for i, alpha_n in enumerate(data["alpha_list"]):
                for j, v_wall in enumerate(data["vw_list"]):
                    p_ssm = data[data_key(v_wall, alpha_n)]
                    points = np.logical_or(p_ssm > p_ssm.max() / 10, z < 3)  # noqa: PLR2004
                    omp, zb, zp, b = params[i, j]
                    p_fit = omp * M(s=z[points] / zp, rb=zb / zp, b=b)
                    rcs_v1[i, j] = np.trapezoid(((p_fit - p_ssm[points]) / p_ssm[points])**2, z[points]) \
                        / np.count_nonzero(points)
        np.testing.assert_allclose(rcs, rcs_v1, rtol=1e-9)
        # The measures differ by an order of magnitude.
        assert np.median(rcs / fit.delta2) < 0.2  # noqa: PLR2004
