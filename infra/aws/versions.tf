terraform {
  required_version = ">= 1.9"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.80"
    }
    random = {
      source  = "hashicorp/random"
      version = "~> 3.6"
    }
  }
  # No backend on purpose: this design is checked in CI and has never been applied.
}

provider "aws" {
  region = var.region
  default_tags {
    tags = { app = "triallens", managed_by = "terraform" }
  }
}
