# Materials Intelligence platform (Terraform + Kubernetes)

This is **not a new chatbot**. It is the production platform around the three Streamlit apps you already have:

| App | Public URL |
|---|---|
| Agentic AI | https://shyam-gupta-chiliveri.github.io/materials-intelligence/case/ |
| SEM classifier | https://shyam-gupta-chiliveri.github.io/materials-intelligence/sem/ |
| RAG | https://shyam-gupta-chiliveri.github.io/materials-intelligence/rag/ |
| **Materials hub** | https://shyam-gupta-chiliveri.github.io/materials-intelligence/ |

The three desks are GitHub Pages sites. The Terraform and Kubernetes files in this folder are the old plant. They are not the public demos.

## Resume bullets

- Published the case desk, the microscope and the standards desk on GitHub Pages.
- The repository keeps the Kubernetes and Prometheus files from the earlier plant.

## Layout

```
deploy/platform/
  terraform/     OCI VM, network, ports 22/80/443
  k8s/           Deployments, Services, Prometheus, Grafana
  scripts/       k3s install + image import + kubectl apply
```

## Public desks

Open the case desk, the microscope and the standards desk from the table above. The old VM is not the demo.

## Recreate from zero

1. Fill `terraform/terraform.tfvars` from the example (OCI tenancy, key, subnet).
2. `cd terraform && terraform init && terraform apply`
3. SSH to the new VM and run `scripts/bootstrap.sh`

Do **not** `terraform apply` against an existing Always Free VM unless you intend to replace it. The live demo was bootstrapped with `scripts/bootstrap.sh` on the VM that already hosted Docker.
