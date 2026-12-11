"""Views for models."""

import typing as tp

from django.http import HttpRequest, HttpResponse, HttpResponseBadRequest
from django.shortcuts import render

from ptplot.forms import BenchmarkForm
from ptplot.methods import (
    fig_to_response,
    get_object_or_404_related,
    related_stats,
    window_bool_stats,
    window_stats,
)
from ptplot.models import Model
from ptplot.science.spectrum import Engine
from ptplot.views.validation import validate_forms

__all__ = [
    "model_detail",
    "model_detail_plot",
    "model_snr_alpha_beta",
    "model_snr_comparison",
    "model_snr_histogram",
    "model_snr_ubarf_rstar",
    "model_stats_context",
    "models",
]


def model_stats_context(model: Model) -> dict[str, tp.Any]:
    """Get the template context for the statistics of the points and scenarios of a model.

    The model must have been fetched with the annotations of :py:meth:`ptplot.models.model.Model.stats_annotations`,
    and with the points and scenarios prefetched.
    """
    return {
        "point_stats": related_stats(model, "points"),
        "scenario_stats": related_stats(model, "scenarios") if model.has_scenarios else None
    }


def models(request: HttpRequest) -> HttpResponse:
    """Display a list of models from database."""
    models_list = list(Model.objects.annotate(**Model.all_stats_annotations()))
    return render(request, "models.html", {
        "models": models_list,
        "model_stats": window_stats(Model, models_list),
        "huge_alpha_stats": window_bool_stats(Model, models_list, "huge_alpha")
    })


def model_detail(request: HttpRequest, model_id: int) -> HttpResponse:
    """Display a list of benchmark points for a model."""
    model: Model = get_object_or_404_related(
        Model,
        annotate=Model.stats_annotations(),
        prefetch=["points", "scenarios"],
        id=model_id
    )
    validated = validate_forms(request, BenchmarkForm)
    if isinstance(validated, HttpResponseBadRequest):
        return validated
    form = validated.form
    return render(request, "model_detail.html", {"model": model, "form": form, **model_stats_context(model)})


def model_detail_plot(request: HttpRequest, model_id: int) -> HttpResponse:
    """Display the benchmark points for a model on the SNR plots."""
    model: Model = get_object_or_404_related(
        Model,
        annotate=Model.stats_annotations(),
        prefetch=["points", "scenarios"],
        id=model_id
    )
    validated = validate_forms(request, BenchmarkForm)
    if isinstance(validated, HttpResponseBadRequest):
        return validated
    form = validated.form
    return render(
        request,
        "model_detail_plot.html",
        {"model": model, "form": form, **model_stats_context(model)}
    )


def model_snr_alpha_beta(request: HttpRequest, model_id: int) -> HttpResponse:
    r"""Display the SNR values of the model points on the $(\alpha_n, \beta/H)$ plane."""
    model: Model = get_object_or_404_related(
        Model,
        prefetch=["scenarios", "scenarios__points"],
        pk=model_id
    )
    validated = validate_forms(request, BenchmarkForm)
    if isinstance(validated, HttpResponseBadRequest):
        return validated
    form = validated.form

    return fig_to_response(
        model.snr_figure_alpha_beta(
            grid=model.snr_grid_alpha_beta(
                engine=form.cleaned_data["engine"], noise=form.noise,
                legacy_nucleation_cs_max=form.cleaned_data["legacy_nucleation_cs_max"],
                ssm_settings=validated.ssm_settings,
                axes=validated.axes
            )
        )
    )


def model_snr_comparison(request: HttpRequest, model_id: int) -> HttpResponse:
    """Compare the SNR of different engines for a model."""
    model: Model = get_object_or_404_related(
        Model,
        prefetch=["scenarios", "scenarios__points"],
        pk=model_id
    )
    validated = validate_forms(request, BenchmarkForm)
    if isinstance(validated, HttpResponseBadRequest):
        return validated
    form = validated.form

    engine = Engine.engine(form.cleaned_data["engine"])
    return fig_to_response(
        model.snr_comparison(
            grid1=model.snr_grid_alpha_beta(
                engine=Engine.CosWG20bpl, noise=form.noise,
                legacy_nucleation_cs_max=form.cleaned_data["legacy_nucleation_cs_max"],
                ssm_settings=validated.ssm_settings,
                axes=validated.axes
            ),
            grid2=model.snr_grid_alpha_beta(
                engine=Engine.GH21dbpl if engine == Engine.CosWG20bpl else engine,
                noise=form.noise,
                legacy_nucleation_cs_max=form.cleaned_data["legacy_nucleation_cs_max"],
                ssm_settings=validated.ssm_settings,
                axes=validated.axes
            )
        )
    )


def model_snr_histogram(request: HttpRequest, model_id: int) -> HttpResponse:
    """Display a histogram of the SNR values of the model points."""
    model: Model = get_object_or_404_related(
        Model,
        prefetch=["points"],
        id=model_id
    )
    validated = validate_forms(request, BenchmarkForm)
    if isinstance(validated, HttpResponseBadRequest):
        return validated
    form = validated.form

    return fig_to_response(
        model.snr_histogram(
            noise=form.noise,
            legacy_nucleation_cs_max=form.cleaned_data["legacy_nucleation_cs_max"],
            ssm_settings=validated.ssm_settings
        )
    )


def model_snr_ubarf_rstar(request: HttpRequest, model_id: int) -> HttpResponse:
    r"""Display the SNR values of the model points on the $(\bar{U}_f, r_*)$ plane."""
    model: Model = get_object_or_404_related(
        Model,
        prefetch=["scenarios", "scenarios__points"],
        id=model_id
    )
    validated = validate_forms(request, BenchmarkForm)
    if isinstance(validated, HttpResponseBadRequest):
        return validated
    form = validated.form

    return fig_to_response(
        model.snr_figure_ubarf_rstar(
            grid=model.snr_grid_ubarf_rstar(
                noise=form.noise, engine=form.cleaned_data["engine"],
                legacy_nucleation_cs_max=form.cleaned_data["legacy_nucleation_cs_max"],
                ssm_settings=validated.ssm_settings,
                axes=validated.axes
            )
        )
    )
