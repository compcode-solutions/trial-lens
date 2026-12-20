variable "region" {
  description = "Mumbai: closest to the people who would use it."
  type        = string
  default     = "ap-south-1"
}

variable "api_image" {
  description = "Full image address of the FastAPI service, by digest."
  type        = string

  validation {
    condition     = can(regex("@sha256:[0-9a-f]{64}$", var.api_image))
    error_message = "Pin the image by digest, so what was tested is what runs."
  }
}

variable "web_image" {
  description = "Full image address of the Next.js service, by digest."
  type        = string

  validation {
    condition     = can(regex("@sha256:[0-9a-f]{64}$", var.web_image))
    error_message = "Pin the image by digest, so what was tested is what runs."
  }
}

variable "llm_base_url" {
  type = string
}

variable "llm_model" {
  type = string
}

variable "domain" {
  description = "The public name, for example trials.example.com."
  type        = string
}

variable "cloudfront_certificate_arn" {
  description = "ACM certificate for the domain. CloudFront reads it from us-east-1 only."
  type        = string
}

variable "production" {
  description = "true: a standby database in a second zone, two copies of each service, deletion protection."
  type        = bool
  default     = false
}
