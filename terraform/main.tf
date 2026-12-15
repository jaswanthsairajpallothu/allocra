terraform {
  required_version = ">= 1.7"
  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "~> 6.0"
    }
  }
}

provider "google" {
  project = var.project_id
  region  = "asia-south1"
}

data "google_project" "current" {
  project_id = var.project_id
}

locals {
  labels = {
    application = "allocra"
    environment = var.environment
  }
}

resource "google_billing_budget" "project" {
  billing_account = var.billing_account_id
  display_name    = "Allocra ${var.environment} monthly budget"

  budget_filter {
    projects = ["projects/${data.google_project.current.number}"]
  }

  amount {
    specified_amount {
      currency_code = var.budget_currency_code
      units         = var.monthly_budget_amount
    }
  }

  dynamic "threshold_rules" {
    for_each = var.budget_alert_threshold_percentages
    content {
      threshold_percent = threshold_rules.value / 100
      spend_basis       = "CURRENT_SPEND"
    }
  }
}

resource "google_storage_bucket" "objects" {
  name                        = "${var.project_id}-allocra-objects"
  location                    = "asia-south1"
  uniform_bucket_level_access = true
  public_access_prevention    = "enforced"
  labels                      = local.labels

  versioning {
    enabled = true
  }
}

resource "google_pubsub_topic" "domain_events" {
  name   = "allocra-domain-events"
  labels = local.labels
}

resource "google_pubsub_topic" "dead_letter" {
  name   = "allocra-domain-events-dlq"
  labels = local.labels
}

resource "google_pubsub_subscription" "worker" {
  name  = "allocra-worker"
  topic = google_pubsub_topic.domain_events.name

  dead_letter_policy {
    dead_letter_topic     = google_pubsub_topic.dead_letter.id
    max_delivery_attempts = 5
  }

  retry_policy {
    minimum_backoff = "1s"
    maximum_backoff = "60s"
  }
}

resource "google_sql_database_instance" "postgres" {
  name                = "allocra-${var.environment}"
  region              = "asia-south1"
  database_version    = "POSTGRES_16"
  deletion_protection = var.environment == "prod"

  settings {
    tier              = var.cloud_sql_tier
    availability_type = var.cloud_sql_availability_type
    disk_type         = var.cloud_sql_disk_type
    disk_size         = var.cloud_sql_disk_size_gb
    disk_autoresize   = true

    backup_configuration {
      enabled                        = true
      point_in_time_recovery_enabled = true
      transaction_log_retention_days = 7

      backup_retention_settings {
        retained_backups = 7
        retention_unit   = "COUNT"
      }
    }

  }
}

resource "google_sql_database" "allocra" {
  name     = "allocra"
  instance = google_sql_database_instance.postgres.name
}

resource "google_redis_instance" "cache" {
  count          = var.enable_memorystore ? 1 : 0
  name           = "allocra-${var.environment}-redis"
  tier           = "BASIC"
  memory_size_gb = var.redis_memory_gb
  region         = "asia-south1"
  redis_version  = "REDIS_7_0"
  display_name   = "Allocra Redis"
  labels         = local.labels

  lifecycle {
    precondition {
      condition     = !var.enable_memorystore || var.redis_memory_gb != null
      error_message = "Set redis_memory_gb when enable_memorystore is true."
    }
  }
}

resource "google_secret_manager_secret" "identity" {
  secret_id = "allocra-identity-platform"
  replication {
    auto {}
  }
  labels = local.labels
}
