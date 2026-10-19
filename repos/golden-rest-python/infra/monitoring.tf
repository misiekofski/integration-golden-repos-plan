# The dashboard and the alerts, as code.
#
# Success criterion #4 asks for a dashboard and an alert. They ship in the repo
# because an observability setup assembled by hand in a portal session is one that
# nobody can review, nobody can recreate, and that disappears when the person who
# made it moves team.
#
# Two alerts, deliberately. A long list of alerts nobody acts on trains people to
# ignore the channel, which is worse than having none.

resource "azurerm_monitor_action_group" "oncall" {
  name                = "ag-${local.name}-oncall"
  resource_group_name = azurerm_resource_group.this.name
  short_name          = "oncall"

  dynamic "email_receiver" {
    for_each = var.oncall_emails
    content {
      name                    = "email-${email_receiver.key}"
      email_address           = email_receiver.value
      use_common_alert_schema = true
    }
  }

  tags = local.tags
}

# --- Alert 1: we are returning errors -------------------------------------
#
# Server-side failures only. A spike in 4xx means a caller is doing something wrong
# and is not, on its own, a reason to wake anybody; the dashboard shows it.

resource "azurerm_monitor_scheduled_query_rules_alert_v2" "error_rate" {
  name                = "alert-${local.name}-error-rate"
  resource_group_name = azurerm_resource_group.this.name
  location            = azurerm_resource_group.this.location

  evaluation_frequency = "PT5M"
  window_duration      = "PT15M"
  scopes               = [azurerm_application_insights.this.id]
  severity             = 1

  criteria {
    query = <<-KQL
      requests
      | where timestamp > ago(15m)
      | where url !endswith "/health"
      | summarize total = count(), failed = countif(toint(resultCode) >= 500)
      | extend error_rate = iff(total == 0, 0.0, todouble(failed) / todouble(total))
      | project error_rate
    KQL

    time_aggregation_method = "Maximum"
    metric_measure_column   = "error_rate"
    threshold               = var.error_rate_threshold
    operator                = "GreaterThan"

    failing_periods {
      # Two consecutive windows, so a single bad deploy-and-rollback does not page.
      minimum_failing_periods_to_trigger_alert = 2
      number_of_evaluation_periods             = 2
    }
  }

  auto_mitigation_enabled = true

  action {
    action_groups = [azurerm_monitor_action_group.oncall.id]
  }

  description = join(" ", [
    "5xx rate above ${var.error_rate_threshold * 100}% over 15 minutes.",
    "Runbook: docs/runbook.md#the-error-rate-alert-fired.",
    "Health checks are excluded so a probe cannot mask or cause this.",
  ])

  tags = local.tags
}

# --- Alert 2: we are too slow ---------------------------------------------
#
# p95, not mean. A mean latency alert is satisfied by a service where most requests
# are fast and a tenth of them time out.

resource "azurerm_monitor_scheduled_query_rules_alert_v2" "p95_latency" {
  name                = "alert-${local.name}-p95-latency"
  resource_group_name = azurerm_resource_group.this.name
  location            = azurerm_resource_group.this.location

  evaluation_frequency = "PT5M"
  window_duration      = "PT15M"
  scopes               = [azurerm_application_insights.this.id]
  severity             = 2

  criteria {
    query = <<-KQL
      requests
      | where timestamp > ago(15m)
      | where url !endswith "/health"
      | summarize p95 = percentile(duration, 95)
      | project p95
    KQL

    time_aggregation_method = "Maximum"
    metric_measure_column   = "p95"
    threshold               = var.p95_latency_ms
    operator                = "GreaterThan"

    failing_periods {
      minimum_failing_periods_to_trigger_alert = 2
      number_of_evaluation_periods             = 2
    }
  }

  auto_mitigation_enabled = true

  action {
    action_groups = [azurerm_monitor_action_group.oncall.id]
  }

  description = join(" ", [
    "p95 latency above ${var.p95_latency_ms}ms over 15 minutes.",
    "This is the SLO the k6 script in load/ verifies before release.",
    "Runbook: docs/runbook.md#the-latency-alert-fired.",
  ])

  tags = local.tags
}

# --- The dashboard --------------------------------------------------------
#
# Deliberately small: traffic, errors, latency, and the slowest operations. Four
# things somebody can read in ten seconds at 3am. A forty-tile dashboard is a
# dashboard nobody looks at.

resource "azurerm_portal_dashboard" "this" {
  name                = "dash-${local.name}"
  resource_group_name = azurerm_resource_group.this.name
  location            = azurerm_resource_group.this.location
  tags                = local.tags

  dashboard_properties = templatefile("${path.module}/dashboard.json.tftpl", {
    app_insights_id   = azurerm_application_insights.this.id
    app_insights_name = azurerm_application_insights.this.name
    resource_group    = azurerm_resource_group.this.name
    subscription_id   = data.azurerm_client_config.current.subscription_id
    service_name      = "orders-api"
    environment       = var.environment
  })
}
