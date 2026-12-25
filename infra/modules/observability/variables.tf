variable "log_group_name" {
  type    = string
  default = "/sentinel/app"
}

variable "log_retention_days" {
  type    = number
  default = 7
}

variable "alarms_enabled" {
  description = "Create the SNS topic and the alarms (Floor 6)."
  type        = bool
  default     = false
}

variable "alert_email" {
  description = "Where SNS sends alarm emails."
  type        = string
}

variable "instance_id" {
  description = "The instance the recover alarm watches."
  type        = string
}

variable "heartbeat_minutes" {
  description = "Minutes without a heartbeat before the alarm fires."
  type        = number
  default     = 5
}
