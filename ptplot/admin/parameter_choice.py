"""Parameter choice admin."""

from django.contrib import admin

from ptplot import models
from ptplot.admin.base import CustomModelAdmin, admin_site
import ptplot.methods.admin as admin_methods

__all__ = ["ParameterChoiceAdmin"]


@admin.register(models.ParameterChoice, site=admin_site)
class ParameterChoiceAdmin(CustomModelAdmin):
    """Admin for parameter choices."""

    list_display = [
        "long_label", "model_link", "number", "scenario_link",
        "v_wall", "alpha_n", "beta_tilde", "T_star", "g_star"
    ]
    list_filter = ["g_star"]
    list_select_related = ["model", "scenario"]
    search_fields = [
        "long_label", "short_label",
        "model__name", "scenario__name",
        "alpha_n", "beta_tilde", "T_star", "g_star"
    ]
    autocomplete_fields = ["model", "scenario"]

    model_link = admin_methods.generate_link("model")
    scenario_link = admin_methods.generate_link("scenario")
