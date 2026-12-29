terraform {
  backend "s3" {
    bucket       = "devops-task-board-tfstate-245177344794"
    key          = "task-board/terraform.tfstate"
    region       = "ap-south-1"
    encrypt      = true
    use_lockfile = true
  }
}
