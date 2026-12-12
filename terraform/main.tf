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
  region  = var.primary_region
}

locals {
  labels = {
    application = "allocra"
    environment = var.environment
  }
}

resource "google_storage_bucket" "objects" {
  name                        = "${var.project_id}-allocra-objects"
  location                    = var.primary_region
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
    dead_letter_topic = google_pubsub_topic.dead_letter.id
    max_delivery_attempts = 5
  }

  retry_policy {
    minimum_backoff = "1s"
    maximum_backoff = "60s"
  }
}

resource "google_sql_database_instance" "postgres" {
  name             = "allocra-${var.environment}"
  region           = var.primary_region
  database_version = "POSTGRES_16"
  deletion_protection = var.environment == "prod"

  settings {
    tier                        = var.cloud_sql_tier
    availability_type           = var.environment == "prod" ? "REGIONAL" : "ZONAL"
    disk_type                   = "PD_SSD"
    disk_size                   = 100
    disk_autoresize             = true

    backup_configuration {
      enabled                        = true
      point_in_time_recovery_enabled = true
      start_time                     = "02:00"
    }

    database_flags {
      name  = "cloudsql.enable_pgaudit"
      value = "on"
    }
  }
}

resource "google_sql_database" "allocra" {
  name     = "allocra"
  instance = google_sql_database_instance.postgres.name
}

resource "google_redis_instance" "cache" {
  name           = "allocra-${var.environment}-redis"
  tier           = var.environment == "prod" ? "STANDARD_HA" : "BASIC"
  memory_size_gb = var.redis_memory_gb
  region         = var.primary_region
  redis_version  = "REDIS_7_0"
  display_name   = "Allocra Redis"
  labels         = local.labels
}

resource "google_secret_manager_secret" "identity" {
  secret_id = "allocra-identity-platform"
  replication {
    auto {}
  }
  labels = local.labels
}
