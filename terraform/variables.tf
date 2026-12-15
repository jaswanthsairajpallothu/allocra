variable "project_id" {
  type = string
}

variable "environment" {
  type = string
  validation {
    condition     = contains(["dev", "prod"], var.environment)
    error_message = "environment must be dev or prod for the closed beta."
  }
}

variable "billing_account_id" {
  type = string
}

variable "monthly_budget_amount" {
  type    = number
  default = 150
  validation {
    condition     = var.monthly_budget_amount > 0 && floor(var.monthly_budget_amount) == var.monthly_budget_amount
    error_message = "monthly_budget_amount must be a positive whole number."
  }
}

variable "budget_currency_code" {
  type    = string
  default = "INR"
}

variable "budget_alert_threshold_percentages" {
  type    = list(number)
  default = [60, 80, 90, 100]
  validation {
    condition = length(var.budget_alert_threshold_percentages) > 0 && alltrue([
      for threshold in var.budget_alert_threshold_percentages : threshold > 0 && threshold <= 100
    ])
    error_message = "Provide at least one budget alert threshold between 0 and 100 percent."
  }
}

variable "cloud_sql_tier" {
  type = string
}

variable "cloud_sql_availability_type" {
  type    = string
  default = "ZONAL"
  validation {
    condition     = contains(["ZONAL", "REGIONAL"], var.cloud_sql_availability_type)
    error_message = "cloud_sql_availability_type must be ZONAL or REGIONAL."
  }
}

variable "cloud_sql_disk_type" {
  type = string
  validation {
    condition     = contains(["PD_SSD", "PD_HDD"], var.cloud_sql_disk_type)
    error_message = "cloud_sql_disk_type must be PD_SSD or PD_HDD."
  }
}

variable "cloud_sql_disk_size_gb" {
  type = number
  validation {
    condition     = var.cloud_sql_disk_size_gb >= 10 && floor(var.cloud_sql_disk_size_gb) == var.cloud_sql_disk_size_gb
    error_message = "cloud_sql_disk_size_gb must be a whole number of at least 10."
  }
}

variable "enable_memorystore" {
  type    = bool
  default = false
}

variable "redis_memory_gb" {
  type     = number
  nullable = true
  default  = null
  validation {
    condition = var.redis_memory_gb == null || (
      var.redis_memory_gb >= 1 && floor(var.redis_memory_gb) == var.redis_memory_gb
    )
    error_message = "redis_memory_gb must be null or a whole number of at least 1."
  }
}
