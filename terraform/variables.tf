variable "project_id" {
  type = string
}

variable "environment" {
  type    = string
  default = "dev"
  validation {
    condition     = contains(["dev", "staging", "perf", "prod"], var.environment)
    error_message = "environment must be dev, staging, perf, or prod."
  }
}

variable "primary_region" {
  type    = string
  default = "asia-south1"
}

variable "dr_region" {
  type    = string
  default = "asia-south2"
}

variable "cloud_sql_tier" {
  type    = string
  default = "db-custom-2-7680"
}

variable "redis_memory_gb" {
  type    = number
  default = 2
}
