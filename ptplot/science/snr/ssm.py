"""SNR utilities for the Sound Shell Model."""

import dataclasses
import logging

import numpy as np
from pttools.bubble import Bubble
from pttools.export import Extractor, Record
from pttools.models import Model
from pttools.omgw0 import Spectrum
from pttools.ssm.settings import SSMSettings
from pttools.ssm.suppression import SuppressionMethod

from ptplot.science import const
from ptplot.science import type_hints as th
from ptplot.science.noise import Noise, resolve_noise
from ptplot.science.snr.point import extract_record, param_names, spectrum_params
from ptplot.science.spectrum.engine import Engine
from ptplot.science.spectrum.ssm import BAG, PowerSpectrumSSM

__all__ = ["SNRColumn", "snr_column_ssm"]

logger: logging.Logger = logging.getLogger(__name__)


@dataclasses.dataclass(frozen=True, slots=True)
class SNRColumn:
    r"""A column of an SNR grid computed with the Sound Shell Model.

    This is a class instead of a tuple,
    so that :py:func:`pttools.speedup.parallel.run_parallel` can store it in an object array as is.
    The fields cannot be reassigned, but the values of the arrays are filled in when the column is computed.
    """

    #: SNR values for each $y$
    snr: th.FloatArr1D
    #: $\mathcal{H}_* \eta_\text{sh}$ for each $y$
    shock_times: th.FloatArr1D
    #: Power spectra $h^2 \Omega_\text{gw,0}$ [y, f] at the frequencies of the noise curve
    spectra: th.FloatArr2D
    #: Parameters of the spectra for each $y$ by the names of :py:func:`ptplot.science.snr.point.param_names`,
    #: see :py:func:`ptplot.science.snr.point.spectrum_params`
    params: dict[str, th.FloatArr1D]
    #: Records of the computed spectra for exporting, if an extractor was given
    records: list[Record] = dataclasses.field(default_factory=list)


def snr_column_ssm(
        x: th.FloatOrArr1D,
        y: th.FloatArr1D,
        v_wall: float,
        T_star: float,
        g_star: float,
        ubarf_rstar: bool = False,
        adiabatic_index: float = const.DEFAULT_ADIABATIC_INDEX,
        model: Model = BAG,
        noise: Noise | None = None,
        f_star0_factor: float = 1.,
        parallel: bool = False,
        legacy_nucleation_cs_max: bool = False,
        extractor: Extractor | None = None,
        ssm_settings: SSMSettings | None = None) -> SNRColumn:
    r"""Compute a column of an SNR grid with the Sound Shell Model.

    The fluid shell is computed only once for the column, as $x$ is the same for all its points.
    The PTtools spectrum is also computed only once with :py:meth:`pttools.omgw0.spectrum.Spectrum.covering`,
    for a $z$ array that covers the frequencies of the noise curve for all the $y$ values of the column
    (see :py:meth:`pttools.omgw0.spectrum.Spectrum.z_covering`),
    with as dense lookup arrays as for the frequencies
    (see :py:meth:`pttools.omgw0.spectrum.Spectrum.n_z_lookup_covering`),
    and the spectra of the points are created from it, see the ``precomputed`` argument of
    :py:class:`~ptplot.science.spectrum.ssm.PowerSpectrumSSM`.
    The same is done for the datasets of PTtools, see :py:func:`pttools.analysis.dataset.compute_spectra`.
    The SNR values are then computed on the points of the $z$ array, see
    :py:meth:`ptplot.science.spectrum.ssm.PowerSpectrumSSM.power_spectrum`.
    When exporting, the extracted spectra are interpolated to the frequencies of the noise curve
    (see :py:meth:`ptplot.science.spectrum.ssm.PowerSpectrumSSM.interpolated_spectrum`),
    as the exported spectra share the frequencies,
    whereas the $z$ arrays of the columns can differ from each other.
    If the shared spectrum cannot be computed, the spectra are computed separately for the frequencies.
    If the computation of a point fails, its values are NaN, as in :py:func:`ptplot.science.snr.point.snr_point`,
    and if the fluid shell cannot be created, all the values of the column are NaN.
    This is the case also when $\alpha_n$ is outside the valid range of the model, or cannot be solved from
    $\bar{U}_f$ within it, see :py:meth:`pttools.models.model.Model.alpha_n_from_ubarf`.
    The errors are logged.

    :param x: $\alpha_n$ or $\bar{U}_f$, a scalar
    :param y: $\tilde{\beta}$ or $r_*$ values of the column
    :param v_wall: $v_\text{wall}$, wall velocity
    :param T_star: $T_*$, temperature at which the GWs were produced
    :param g_star: $g_*$, degrees of freedom
    :param ubarf_rstar: Whether $x$ and $y$ are $\bar{U}_f$ and $r_*$ instead of $\alpha_n$ and $\tilde{\beta}$
    :param adiabatic_index: $\Gamma$, mean adiabatic index
    :param model: Equation of state model of PTtools
    :param noise: Which noise curve to use
    :param f_star0_factor: Correction factor for $f_{\ast,0}$,
        see :py:class:`~ptplot.science.spectrum.base.PowerSpectrum`
    :param parallel: Enable parallel processing for the spectra
    :param legacy_nucleation_cs_max:
        Use legacy $\max(v_{\text{wall}}, c_s)$ in $\tilde{\beta} \leftrightarrow r_*$ conversion
    :param extractor: Extractor of a :py:class:`pttools.export.exporter.Exporter`.
        If given, the fields of the spectra are extracted for exporting.
        The extraction is done here, so that only the extracted fields have to be sent between the processes
        when the columns are computed in parallel.
    :param ssm_settings: Accuracy settings of the PTtools spectra, defaults to
        :py:class:`~pttools.ssm.settings.SSMSettings`.
        The ``n_z_lookup`` of the shared spectrum is scaled from it, see
        :py:meth:`pttools.omgw0.spectrum.Spectrum.settings_covering`.
    :return: SNR values, $\mathcal{H}_* \eta_\text{sh}$ values,
        power spectra at the frequencies of the noise curve, their parameters, and the records of the spectra
    :raises ValueError: If $x$ is not a scalar
    """
    noise = resolve_noise(noise)
    x_value: float
    if isinstance(x, np.ndarray):
        if x.size != 1:
            raise ValueError(f"x (alpha_n or ubarf) must be a scalar. Got a {x.shape} array.")
        x_value = x.item()
    else:
        x_value = x

    x_name = "ubarf" if ubarf_rstar else "alpha_n"
    y_name = "r_star" if ubarf_rstar else "beta_tilde"
    column = SNRColumn(
        snr=np.full(y.size, np.nan),
        shock_times=np.full(y.size, np.nan),
        spectra=np.full((y.size, noise.f.size), np.nan),
        params={name: np.full(y.size, np.nan) for name in param_names(Engine.SSM)}
    )
    try:
        alpha_n, _ubarf = PowerSpectrumSSM.validate_alpha_ubarf_static(
            alpha_n=None if ubarf_rstar else x_value,
            ubarf=x_value if ubarf_rstar else None,
            v_wall=v_wall,
            adiabatic_index=adiabatic_index,
            cs=const.CS0,
            model=model
        )
        # This is a common case at the edges of the grids, so it's logged without the traceback.
        if not (np.isfinite(alpha_n) and model.alpha_n_min <= alpha_n <= model.alpha_n_max):
            logger.warning(
                "The SNR column with %s=%s, v_wall=%s is outside the valid range of the model: "
                "alpha_n=%s, %s <= alpha_n <= %s",
                x_name, x_value, v_wall, alpha_n, model.alpha_n_min, model.alpha_n_max
            )
            return column
        bubble = Bubble(model=model, v_wall=v_wall, alpha_n=alpha_n)
    except Exception as exc:
        logger.exception(
            "Failed to create the fluid shell for the SNR column with %s=%s, v_wall=%s",
            x_name, x_value, v_wall,
            exc_info=exc
        )
        return column

    def create_spectrum(y_i: float, precomputed: Spectrum | None) -> PowerSpectrumSSM:
        return PowerSpectrumSSM(
            alpha_n=None if ubarf_rstar else x_value,
            ubarf=x_value if ubarf_rstar else None,
            beta_tilde=None if ubarf_rstar else y_i,
            r_star=y_i if ubarf_rstar else None,
            T_star=T_star,
            g_star=g_star,
            v_wall=v_wall,
            adiabatic_index=adiabatic_index,
            model=model,
            bubble=bubble,
            f_star0_factor=f_star0_factor,
            parallel=parallel,
            legacy_nucleation_cs_max=legacy_nucleation_cs_max,
            precomputed=precomputed,
            settings=ssm_settings
        )

    shared_spectrum: Spectrum | None = None
    try:
        shared_spectrum = Spectrum.covering(
            bubble,
            noise.f,
            T_star=T_star,
            g_star=g_star,
            beta_tilde=None if ubarf_rstar else y,
            r_star=y if ubarf_rstar else None,
            settings=ssm_settings,
            f_star0_factor=f_star0_factor,
            # These are the same as for the spectra computed by PowerSpectrumSSM.
            allow_beta_tilde_for_simultaneous=True,
            suppression_method=SuppressionMethod.EXT_CONSTANT,
            parallel=parallel
        )
    except Exception as exc:
        logger.exception(
            "Failed to compute the shared spectrum for the SNR column with %s=%s, v_wall=%s. "
            "Computing the spectra separately.",
            x_name, x_value, v_wall,
            exc_info=exc
        )

    for i, y_i in enumerate(y):
        try:
            spectrum = create_spectrum(y_i, precomputed=shared_spectrum)
            # Error logging is handled in this function
            omgw0_h2, snr = spectrum.power_spectrum(noise.f, noise=noise, log_errors=False)
            shock_time = spectrum.H_star_eta_sh
        except Exception as exc:
            logger.exception(
                "Failed to compute SNR for %s=%s, %s=%s, T_star=%s, g_star=%s, v_wall=%s, noise=%s, engine=SSM",
                x_name, x_value, y_name, y_i, T_star, g_star, v_wall, noise,
                exc_info=exc
            )
            continue
        column.snr[i] = snr
        column.shock_times[i] = shock_time
        column.spectra[i] = omgw0_h2
        for name, value in spectrum_params(spectrum).items():
            column.params[name][i] = value
        if extractor is not None:
            record = extract_record(spectrum, extractor)
            if record is not None:
                column.records.append(record)
    return column
