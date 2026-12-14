"""Views for forms."""

import contextlib

from django.http import HttpRequest, HttpResponse
from django.shortcuts import render

from ptplot.forms import MultipleForm, ParameterChoiceForm, PTPlotForm
from ptplot.methods import fig_to_response, get_object_or_404_related
from ptplot.models import Model
from ptplot.science.plot.snr_alpha_beta import SNRFigureAlphaBeta
from ptplot.science.snr.grid_alpha_beta import SNRGridAlphaBeta
from ptplot.science.spectrum.engine import Engine
from ptplot.science.spectrum.engines import ENGINE_NAMES

__all__ = ["multiple", "parameter_choice_form", "single"]


def multiple(request: HttpRequest) -> HttpResponse:
    """Plot many points - manual input."""
    if request.method == "POST":
        form = MultipleForm(request.POST)

        if form.is_valid():
            # querystring = request.GET.urlencode()
            # usetex = form.cleaned_data["usetex"]

            table_lines = form.cleaned_data["table"].splitlines()
            alpha_ns = []
            beta_tildes = []
            labels = []

            read_lines = 0

            for table_line in table_lines:
                line = table_line.strip()
                if len(line) == 0 or line[0] == "#":
                    continue

                read_lines += 1

                bits = line.split(",")
                alpha_ns.append(float(bits[0]))
                beta_tildes.append(float(bits[1]))
                with contextlib.suppress(IndexError):
                    labels.append(bits[2].strip())

            label_list_final = [labels] if len(labels) == read_lines else None

            fig = SNRFigureAlphaBeta(
                grid=SNRGridAlphaBeta(
                    v_wall=form.cleaned_data["v_wall"],
                    T_star=form.cleaned_data["T_star"],
                    g_star=form.cleaned_data["g_star"],
                    alpha_n_points=alpha_ns,
                    beta_tilde_points=beta_tildes,
                    v_wall_points=form.cleaned_data["v_wall"],
                    labels_points=label_list_final,
                    noise=form.noise,
                    engine=form.cleaned_data["engine"],
                    legacy_nucleation_cs_max=form.cleaned_data["legacy_nucleation_cs_max"]
                )
            ).matplotlib()
            return fig_to_response(fig)
    # Form not valid or not filled out
    return render(request, "multiple.html", {"form": MultipleForm()})


def parameter_choice_form(request: HttpRequest) -> HttpResponse:
    """Show the form for choosing the parameters of a single point."""
    model = get_object_or_404_related(Model, prefetch=["points"], id=1)
    form = ParameterChoiceForm()
    context = {
        "model": model.name,
        "form": form,
    }
    return render(request, "parameterchoice.html", context)


def single(request: HttpRequest) -> HttpResponse:
    """Plot a single case - both query form and results."""
    if request.method == "GET":
        form = PTPlotForm(request.GET if request.GET else None)
        querystring = request.GET.urlencode()
    elif request.method == "POST":
        form = PTPlotForm(request.POST if request.POST else None)
        querystring = request.POST.urlencode()
    else:
        return render(request, "single.html", {"form": PTPlotForm()})

    if not form.is_valid():
        return render(request, "single.html", {"form": form})

    context = {
        "form": form,
        "querystring": querystring,
        "v_wall": form.cleaned_data["v_wall"],
        "alpha_n": form.cleaned_data["alpha_n"],
        "beta_tilde": form.cleaned_data["beta_tilde"],
        "T_star": form.cleaned_data["T_star"],
        "g_star": form.cleaned_data["g_star"],
        "noise": form.noise,
        "legacy_nucleation_cs_max": form.cleaned_data["legacy_nucleation_cs_max"],
        "engine_name": ENGINE_NAMES[form.cleaned_data["engine"]],
        "is_ssm": form.cleaned_data["engine"] == Engine.SSM,
        "css2": form.cleaned_data["css2"],
        "csb2": form.cleaned_data["csb2"]
    }
    return render(request, "single_result.html", context)
