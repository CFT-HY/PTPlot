"""Views for points."""

from django.http import HttpRequest, HttpResponse, HttpResponseBadRequest
from django.shortcuts import render

from ptplot.forms import BenchmarkForm
from ptplot.methods import fig_to_response, get_object_or_404_related
from ptplot.models import ParameterChoice
from ptplot.science.spectrum import Engine
from ptplot.views.validation import validate_forms

__all__ = [
    "model_point_bubble_v",
    "model_point_bubble_w",
    "model_point_csv",
    "model_point_plot",
    "model_point_ps",
    "model_point_snr_alpha_beta",
    "model_point_snr_comparison",
    "model_point_snr_ubarf_rstar",
]


def model_point_plot(request: HttpRequest, model_id: int, point_id: int) -> HttpResponse:
    """Display an individual model point on the SNR and PS plots."""
    point: ParameterChoice = get_object_or_404_related(
        ParameterChoice,
        related=["model"],
        prefetch=["model__points", "model__scenarios"],
        model__id=model_id,
        number=point_id
    )
    validated = validate_forms(request, BenchmarkForm)
    if isinstance(validated, HttpResponseBadRequest):
        return validated
    form = validated.form
    return render(
        request,
        "model_point_plot.html",
        {"model": point.model, "point": point, "form": form}
    )


def model_point_snr_alpha_beta(request: HttpRequest, model_id: int, point_id: int) -> HttpResponse:
    r"""Display an individual model point on the $\alpha_n, \beta/H$ SNR plot."""
    point: ParameterChoice = get_object_or_404_related(
        ParameterChoice,
        related=["model", "scenario"],
        model__id=model_id,
        number=point_id
    )
    validated = validate_forms(request, BenchmarkForm)
    if isinstance(validated, HttpResponseBadRequest):
        return validated
    form = validated.form

    return fig_to_response(
        point.snr_figure_alpha_beta(
            grid=point.snr_grid_alpha_beta(
                engine=form.cleaned_data["engine"], noise=form.noise,
                legacy_nucleation_cs_max=form.cleaned_data["legacy_nucleation_cs_max"],
                ssm_settings=validated.ssm_settings,
                axes=validated.axes
            )
        )
    )


def model_point_snr_comparison(request: HttpRequest, model_id: int, point_id: int) -> HttpResponse:
    r"""Compare the SNR of different engines for a model point."""
    point: ParameterChoice = get_object_or_404_related(
        ParameterChoice,
        related=["model", "scenario", "scenario__model"],
        model__id=model_id,
        number=point_id
    )
    validated = validate_forms(request, BenchmarkForm)
    if isinstance(validated, HttpResponseBadRequest):
        return validated
    form = validated.form

    engine = Engine.engine(form.cleaned_data["engine"])
    return fig_to_response(
        point.snr_comparison(
            grid1=point.snr_grid_alpha_beta(
                engine=Engine.CosWG20bpl, noise=form.noise,
                legacy_nucleation_cs_max=form.cleaned_data["legacy_nucleation_cs_max"],
                ssm_settings=validated.ssm_settings,
                axes=validated.axes
            ),
            grid2=point.snr_grid_alpha_beta(
                engine=Engine.GH21dbpl if engine == Engine.CosWG20bpl else engine,
                noise=form.noise,
                legacy_nucleation_cs_max=form.cleaned_data["legacy_nucleation_cs_max"],
                ssm_settings=validated.ssm_settings,
                axes=validated.axes
            )
        )
    )


def model_point_snr_ubarf_rstar(request: HttpRequest, model_id: int, point_id: int) -> HttpResponse:
    r"""Display an individual model point on the $\bar{U}_f, r_*$ SNR plot."""
    point: ParameterChoice = get_object_or_404_related(
        ParameterChoice,
        related=["model", "scenario", "scenario__model"],
        model__id=model_id,
        number=point_id
    )
    validated = validate_forms(request, BenchmarkForm)
    if isinstance(validated, HttpResponseBadRequest):
        return validated
    form = validated.form

    return fig_to_response(
        point.snr_figure_ubarf_rstar(
            grid=point.snr_grid_ubarf_rstar(
                engine=form.cleaned_data["engine"], noise=form.noise,
                legacy_nucleation_cs_max=form.cleaned_data["legacy_nucleation_cs_max"],
                ssm_settings=validated.ssm_settings,
                axes=validated.axes
            )
        )
    )


def model_point_csv(request: HttpRequest, model_id: int, point_id: int) -> HttpResponse:
    """Get the CSV data of a model point."""
    point: ParameterChoice = get_object_or_404_related(
        ParameterChoice,
        related=["model", "scenario", "scenario__model"],
        model__id=model_id,
        number=point_id
    )
    validated = validate_forms(request, BenchmarkForm)
    if isinstance(validated, HttpResponseBadRequest):
        return validated
    form = validated.form

    return HttpResponse(
        point.csv(
            noise=form.noise, engine=form.cleaned_data["engine"],
            legacy_nucleation_cs_max=form.cleaned_data["legacy_nucleation_cs_max"],
            ssm_settings=validated.ssm_settings
        ),
        content_type="text/csv"
    )


def model_point_ps(request: HttpRequest, model_id: int, point_id: int) -> HttpResponse:
    """Display the power spectrum of an individual model point."""
    point: ParameterChoice = get_object_or_404_related(
        ParameterChoice,
        related=["model", "scenario", "scenario__model"],
        model__id=model_id,
        number=point_id
    )
    validated = validate_forms(request, BenchmarkForm)
    if isinstance(validated, HttpResponseBadRequest):
        return validated
    form = validated.form

    return fig_to_response(
        point.power_spectrum_figure(
            noise=form.noise, engine=form.cleaned_data["engine"],
            legacy_nucleation_cs_max=form.cleaned_data["legacy_nucleation_cs_max"],
            ssm_settings=validated.ssm_settings
        )
    )


def model_point_bubble_v(request: HttpRequest, model_id: int, point_id: int) -> HttpResponse:  # noqa: ARG001
    """Display the fluid velocity profile of the SSM bubble of an individual model point."""
    point: ParameterChoice = get_object_or_404_related(
        ParameterChoice,
        related=["model", "scenario", "scenario__model"],
        model__id=model_id,
        number=point_id
    )
    return fig_to_response(point.bubble_v_figure())



def model_point_bubble_w(request: HttpRequest, model_id: int, point_id: int) -> HttpResponse:  # noqa: ARG001
    """Display the enthalpy profile of the SSM bubble of an individual model point."""
    point: ParameterChoice = get_object_or_404_related(
        ParameterChoice,
        related=["model", "scenario", "scenario__model"],
        model__id=model_id,
        number=point_id
    )
    return fig_to_response(point.bubble_w_figure())
