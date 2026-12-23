# Immagine dell'app:
#   * basata su python slim (Debian minimale) con i pacchetti di sistema aggiornati
#   * eseguita da un utente non-root senza shell di login
#   * nessun pacchetto di build: l'app usa solo la libreria standard, niente pip
# Nota onesta: l'immagine slim contiene comunque /bin/sh. Per toglierla servirebbe
# un'immagine "distroless", con il costo di un debug piu' scomodo.
#
# Il digest fissa il contenuto esatto (un tag si puo' spostare). Lo aggiorna Dependabot; fra un
# aggiornamento e l'altro le patch di sistema arrivano dall'apt-get upgrade qui sotto.
FROM python:3.15-slim@sha256:614f36057c9e5cc2d5e0f537d9e6986170e27bc010d05aefe969ab3e11da9f5f

# Aggiorna i pacchetti di sistema (per le patch di sicurezza) e pulisci.
RUN apt-get update && apt-get upgrade -y && rm -rf /var/lib/apt/lists/*

# L'app non installa nulla a runtime, quindi pip non serve: porta con se' copie di altre
# librerie (urllib3, msgpack, setuptools) con le loro vulnerabilita'. Via anche ensurepip,
# che ne tiene una copia da cui reinstallarlo.
RUN python3 -m pip uninstall -y --root-user-action=ignore pip \
 && rm -rf "$(python3 -c 'import ensurepip, os; print(os.path.dirname(ensurepip.__file__))')"

# Crea un utente e un gruppo non-root con UID/GID fissi.
RUN groupadd --gid 10001 app && useradd --uid 10001 --gid app --no-create-home --shell /usr/sbin/nologin app

WORKDIR /app
COPY app/app.py /app/app.py

# Variabili di ambiente di default; si sovrascrivono a runtime.
ENV PORT=8080 \
    APP_NAME=k8s-secure-app \
    PYTHONUNBUFFERED=1

# Passa all'utente non-root PRIMA di dichiarare il comando.
USER 10001

EXPOSE 8080

# Healthcheck a livello di immagine (Docker/Compose lo usano; Kubernetes usa le sue probe).
# Forma JSON (exec): niente /bin/sh in mezzo; la porta la legge Python da $PORT.
HEALTHCHECK --interval=30s --timeout=3s --start-period=5s --retries=3 \
  CMD ["python3", "-c", "import os,sys,urllib.request; port=os.environ.get('PORT','8080'); sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:'+port+'/healthz').status==200 else 1)"]

CMD ["python3", "/app/app.py"]
