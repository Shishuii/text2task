# vLLM model server on OpenShift

Serves an open-weight vision-language model for `vtf.harness.evaluate --client openai`.

## 1. Log in (kubeconfig kept inside the repo, gitignored)

```bash
export KUBECONFIG=$PWD/.kube/config
# preferred: verify the API certificate with the cluster CA
oc login https://<cluster-api-url>:6443 --certificate-authority=<ca.crt> -u <your-user>
```

## 2. Pick the model for the GPU

```bash
oc get nodes -l nvidia.com/gpu.present=true \
  -o custom-columns=NODE:.metadata.name,GPU:.metadata.labels.nvidia\\.com/gpu\\.product,MEM_MiB:.metadata.labels.nvidia\\.com/gpu\\.memory,COUNT:.status.allocatable.nvidia\\.com/gpu
```

| GPU memory | MODEL in vllm.yaml | Notes |
| --- | --- | --- |
| 16 GB (T4, V100-16) | `Qwen/Qwen3-VL-4B-Instruct` | add `--dtype=half` (no bf16 before Ampere), `--max-model-len=8192` |
| 24 GB (A10, L4, 3090/4090) | `Qwen/Qwen3-VL-8B-Instruct` | default settings |
| 40 to 48 GB (A100-40, L40S, A6000) | `Qwen/Qwen3-VL-8B-Instruct` | room for longer context and batching |
| 80 GB (A100-80, H100) | `Qwen/Qwen3-VL-30B-A3B-Instruct` | stronger; MoE with ~3B active parameters |

## 3. Deploy

```bash
oc apply -f deploy/vllm/vllm.yaml        # namespace, PVC, deployment, service
oc -n vtf-models create secret generic vllm-api-key --from-literal=key="$(openssl rand -hex 24)"
oc -n vtf-models rollout status deploy/vllm --timeout=60m   # first start downloads the weights
oc -n vtf-models logs -f deploy/vllm                         # watch download and startup
```

## 4. Evaluate through a port-forward (nothing is exposed publicly)

```bash
oc -n vtf-models port-forward svc/vllm 8000:8000 &
export VLLM_BASE_URL=http://localhost:8000/v1
export VLLM_API_KEY=$(oc -n vtf-models get secret vllm-api-key -o jsonpath='{.data.key}' | base64 -d)
conda run -n py11 --live-stream python -m vtf.harness.evaluate --data data/panel_l2 \
  --client openai --model Qwen/Qwen3-VL-8B-Instruct --limit 100 --concurrency 8
```

## Tear down

```bash
oc delete namespace vtf-models    # removes the server and the downloaded weights
```
