# k8s-secure-app

A minimal Python web app, packaged and deployed the secure way: a non-root container with a read-only filesystem, and Kubernetes manifests with a locked-down securityContext, resource limits, health probes and network policies. The app itself is deliberately tiny (standard library only) so the focus is on *how it is shipped*, not what it does.

It connects to my ITS coursework on container engines and Kubernetes, and reuses the CI approach from my [ci-security-pipeline](https://github.com/ele404/ci-security-pipeline).

## The app

Three endpoints, no dependencies:

| Route | Purpose |
|---|---|
| `GET /` | A hello message (JSON) |
| `GET /healthz` | Liveness: the process is alive |
| `GET /readyz` | Readiness: ready to serve traffic (503 during shutdown) |

It reads `PORT` and `APP_NAME` from the environment, logs to stdout, and shuts down cleanly on `SIGTERM` (it stops reporting ready, then stops), which is what an orchestrator expects.

## Run it

Locally with Python:

```
python3 app/app.py
curl http://localhost:8080/healthz
```

With Docker:

```
docker compose up --build
curl http://localhost:8080/
```

On Kubernetes (for example a local `kind` or `minikube` cluster):

```
# build and push your image, then set it in k8s/deployment.yaml
kubectl apply -f k8s/            # 00-namespace.yaml sorts first, so the namespace exists in time
kubectl -n k8s-secure-app get pods
kubectl -n k8s-secure-app port-forward svc/k8s-secure-app 8080:80
```

## Security choices

### Container (Dockerfile)

- **`python:3.13-slim` base, pinned by digest**, so a build starts from exactly the image that was reviewed. Dependabot proposes the newer digest; system packages are upgraded at build time in between. The slim image still contains `/bin/sh`; removing it would mean a distroless image, at the cost of harder debugging.
- **Runs as a non-root user** (UID 10001), created in the image. The Kubernetes manifest uses the same UID.
- **No shell login** for that user, no build tools in the final image.
- **No `pip`**: the app uses only the standard library, and pip bundles its own copies of other libraries, which bring their vulnerabilities along.
- A `HEALTHCHECK` for Docker/Compose (Kubernetes uses its own probes).

### Kubernetes (k8s/)

| Setting | Why |
|---|---|
| `runAsNonRoot: true`, `runAsUser: 10001` | The pod refuses to run as root. |
| `readOnlyRootFilesystem: true` | The app writes nothing, so its filesystem is read-only. A compromise cannot drop files. |
| `allowPrivilegeEscalation: false` | No gaining more privileges via setuid binaries. |
| `capabilities: drop: [ALL]` | A web app needs no Linux capabilities. |
| `seccompProfile: RuntimeDefault` | The runtime's default syscall filter. |
| `resources.limits` | A bug cannot consume the whole node. |
| liveness / readiness probes | Kubernetes restarts a dead pod and only sends traffic to ready ones. |
| Own namespace with Pod Security Standards `restricted` | The cluster itself rejects any pod in the namespace that runs as root, allows privilege escalation, keeps capabilities or has no seccomp profile, so the settings below are enforced, not just written down. |
| `imagePullPolicy: Always` | Every start asks the registry for the tag's current image, so a re-pushed tag cannot leave an old, cached version running. Once the image is built, pin it by digest (`image@sha256:...`); until then that check is skipped with the reason in an annotation. |
| `automountServiceAccountToken: false` | The app never calls the Kubernetes API, so the pod gets no service-account token: someone inside the container has no credentials for the cluster. |
| NetworkPolicy default-deny | Without it, every pod can talk to every pod. These policies deny all, then allow only inbound 8080 and outbound DNS to the cluster's DNS pods (`k8s-app: kube-dns` in `kube-system`, the label used by kubeadm, kind and minikube). |

The `compose.yaml` mirrors the same choices (`read_only`, `cap_drop: ALL`, `no-new-privileges`, resource limits) so local Docker behaves like the cluster.

These are the defaults a Kubernetes security scanner (or the Pod Security Standards "restricted" profile) looks for, and the opposite of the permissive defaults you get if you leave them out.

## Testing

```
python3 -m unittest discover -v
```

6 tests, no network beyond localhost: they start the real server on a free port and make HTTP requests to each endpoint, including the 503 from `/readyz` during shutdown and the 404 path. One test starts `app.py` as a separate process, sends it SIGTERM (what Kubernetes sends when it stops a pod) and checks that it exits cleanly within a few seconds. These run in CI on Python 3.9 and 3.13.

The **manifests** have been validated with kubeconform 0.6.7 against the Kubernetes schemas (`-strict`, 5 resources, all valid), the same check the CI runs, after comparing the kubeconform archive with its published SHA-256. The **container build and image scan** (Trivy) run in CI. The first scan found five HIGH vulnerabilities, all in libraries bundled inside `pip`, so `pip` was removed from the image instead of silencing the scan. The Dockerfile and manifests are checked for internal consistency (the UID in the Dockerfile matches the manifest, the service selector matches the deployment, the ports line up). The NetworkPolicies have not been tested on a cluster with a network plugin that enforces them.

Trivy is pinned to the commit SHA published as safe after the March 2026 supply-chain incident (see ci-security-pipeline for the explanation).

## Limits

- The app is a demo. It has no real functionality, no persistence, no TLS (that belongs at an ingress).
- The NetworkPolicy allows ingress from any pod in the namespace; in a real setup you would restrict it to an ingress controller with a namespace/pod selector. This is noted in the manifest.
- No Ingress resource is included, since that depends on your cluster's ingress controller.

## License

MIT, see [LICENSE](LICENSE).
