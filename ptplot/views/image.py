"""Views for images."""

from django.http import HttpRequest, HttpResponse, HttpResponseBadRequest, HttpResponseNotAllowed

from ptplot.forms import PTPlotForm
from ptplot.methods import fig_to_response
from ptplot.science.plot.bubble import bubble_v_figure, bubble_w_figure
from ptplot.science.plot.ps import power_spectrum_figure
from ptplot.science.plot.snr_alpha_beta import SNRFigureAlphaBeta
from ptplot.science.plot.snr_ubarf_rstar import SNRFigureUbarfRStar
from ptplot.science.snr.grid_alpha_beta import SNRGridAlphaBeta
from ptplot.science.snr.grid_ubarf_rstar import SNRGridUbarfRStar
from ptplot.science.spectrum.create import power_spectrum
from ptplot.views.validation import validate_forms

__all__ = ["bubble_v", "bubble_w", "ps_image", "snr_alpha_beta", "snr_ubarf_rstar"]


def bubble_v(request: HttpRequest) -> HttpResponse:
    """Fluid velocity profile of the Sound Shell Model bubble."""
    if request.method != "GET":
        return HttpResponseNotAllowed(["GET"])

    validated = validate_forms(request, PTPlotForm)
    if isinstance(validated, HttpResponseBadRequest):
        return validated
    form = validated.form

    return fig_to_response(bubble_v_figure(
        v_wall=form.cleaned_data["v_wall"],
        alpha_n=form.cleaned_data["alpha_n"],
        css2=form.cleaned_data["css2"],
        csb2=form.cleaned_data["csb2"]
    ))


def bubble_w(request: HttpRequest) -> HttpResponse:
    """Enthalpy profile of the Sound Shell Model bubble."""
    if request.method != "GET":
        return HttpResponseNotAllowed(["GET"])

    validated = validate_forms(request, PTPlotForm)
    if isinstance(validated, HttpResponseBadRequest):
        return validated
    form = validated.form

    return fig_to_response(bubble_w_figure(
        v_wall=form.cleaned_data["v_wall"],
        alpha_n=form.cleaned_data["alpha_n"],
        css2=form.cleaned_data["css2"],
        csb2=form.cleaned_data["csb2"]
    ))


def ps_image(request: HttpRequest) -> HttpResponse:
    """Power spectrum plot with sensitivity curve."""
    if request.method != "GET":
        return HttpResponseNotAllowed(["GET"])

    validated = validate_forms(request, PTPlotForm)
    if isinstance(validated, HttpResponseBadRequest):
        return validated
    form = validated.form

    spectrum = power_spectrum(
        T_star=form.cleaned_data["T_star"],
        g_star=form.cleaned_data["g_star"],
        v_wall=form.cleaned_data["v_wall"],
        alpha_n=form.cleaned_data["alpha_n"],
        beta_tilde=form.cleaned_data["beta_tilde"],
        engine=form.cleaned_data["engine"],
        model=form.model,
        legacy_nucleation_cs_max=form.cleaned_data["legacy_nucleation_cs_max"],
        ssm_settings=validated.ssm_settings
    )
    fig = power_spectrum_figure(
        spectra=spectrum,
        noise=form.noise,
    )
    return fig_to_response(fig)


def snr_alpha_beta(request: HttpRequest) -> HttpResponse:
    r"""SNR plot with $\alpha_n$ on the x-axis and $\beta/H$ on the y-axis."""
    if request.method != "GET":
        return HttpResponseNotAllowed(["GET"])

    validated = validate_forms(request, PTPlotForm)
    if isinstance(validated, HttpResponseBadRequest):
        return validated
    form = validated.form

    return fig_to_response(fig=SNRFigureAlphaBeta(
        grid=SNRGridAlphaBeta(
            v_wall=form.cleaned_data["v_wall"],
            T_star=form.cleaned_data["T_star"],
            g_star=form.cleaned_data["g_star"],
            alpha_n_points=form.cleaned_data["alpha_n"],
            beta_tilde_points=form.cleaned_data["beta_tilde"],
            v_wall_points=form.cleaned_data["v_wall"],
            noise=form.noise,
            engine=form.cleaned_data["engine"],
            model=form.model,
            legacy_nucleation_cs_max=form.cleaned_data["legacy_nucleation_cs_max"],
            ssm_settings=validated.ssm_settings,
            axes=validated.axes
        )
    ).matplotlib())


def snr_ubarf_rstar(request: HttpRequest) -> HttpResponse:
    """SNR plot with UbarF on the x-axis and H_n R_* on the y-axis."""
    if request.method != "GET":
        return HttpResponseNotAllowed(["GET"])

    validated = validate_forms(request, PTPlotForm)
    if isinstance(validated, HttpResponseBadRequest):
        return validated
    form = validated.form

    return fig_to_response(fig=SNRFigureUbarfRStar(
        grid=SNRGridUbarfRStar(
            v_wall=form.cleaned_data["v_wall"],
            T_star=form.cleaned_data["T_star"],
            g_star=form.cleaned_data["g_star"],
            alpha_n_points=form.cleaned_data["alpha_n"],
            beta_tilde_points=form.cleaned_data["beta_tilde"],
            v_wall_points=form.cleaned_data["v_wall"],
            noise=form.noise,
            engine=form.cleaned_data["engine"],
            model=form.model,
            legacy_nucleation_cs_max=form.cleaned_data["legacy_nucleation_cs_max"],
            ssm_settings=validated.ssm_settings,
            axes=validated.axes
        )
    ).matplotlib())
