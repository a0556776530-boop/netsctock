#!/usr/bin/env bash
# NetStock updater for the closed network (Linux/macOS version of install.ps1).
# Run from the folder that holds netstock-image-<tag>.tar and netstock-<ver>.tgz:
#   bash install.sh [--namespace NS] [--repository REG/PATH/netstock] [--yes]
# It finds the running NetStock, shows what it will do, asks once, then loads
# the image, pushes it to the same registry and upgrades the release.
# Nothing in the database is touched.

set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
LOG="$HERE/install-log-$(date +%Y%m%d-%H%M%S).txt"
exec > >(tee -a "$LOG") 2>&1

NAMESPACE=""; REPOSITORY=""; YES=0
while [ $# -gt 0 ]; do
  case "$1" in
    --namespace)  NAMESPACE="$2"; shift 2 ;;
    --repository) REPOSITORY="$2"; shift 2 ;;
    --yes|-y)     YES=1; shift ;;
    *) echo "Unknown option: $1"; exit 2 ;;
  esac
done

c_cyan=$'\e[36m'; c_green=$'\e[32m'; c_yellow=$'\e[33m'; c_red=$'\e[31m'; c_off=$'\e[0m'
step() { echo; echo "${c_cyan}[$1/6] $2${c_off}"; }
ok()   { echo "${c_green}      OK  $1${c_off}"; }
warn() { echo "${c_yellow}      $1${c_off}"; }
stop() { echo; echo "${c_red}STOPPED: $1${c_off}"; echo "${c_yellow}Nothing after this point was changed. Log: $LOG${c_off}"; exit 1; }
confirm() {
  [ "$YES" = 1 ] && return 0
  read -r -p "      $1 [y/n] " a </dev/tty
  [[ "$a" =~ ^[[:space:]]*(y|yes)[[:space:]]*$ ]]
}

echo "============================================================"
echo "  NetStock - update installer"
echo "============================================================"

# -- 1. Files and tools --------------------------------------------------------
step 1 "Checking files and tools"
TAR="$(ls "$HERE"/netstock-image-*.tar 2>/dev/null | sort | tail -1)"
[ -n "$TAR" ] || stop "netstock-image-*.tar not found next to this script ($HERE)."
CHART="$(ls "$HERE"/netstock-*.tgz 2>/dev/null | sort | tail -1)"
[ -n "$CHART" ] || stop "Helm chart netstock-*.tgz not found next to this script ($HERE)."
NEW_TAG="$(basename "$TAR" .tar)"; NEW_TAG="${NEW_TAG#netstock-image-}"
LOCAL_IMAGE="netstock:$NEW_TAG"
ok "new version: $NEW_TAG"

CTR=""; for c in docker podman; do command -v "$c" >/dev/null && { CTR="$c"; break; }; done
[ -n "$CTR" ] || stop "Neither docker nor podman is installed on this machine."
KC="";  for c in oc kubectl;   do command -v "$c" >/dev/null && { KC="$c"; break; }; done
[ -n "$KC" ] || stop "Neither oc nor kubectl is installed on this machine."
HAS_HELM=0; command -v helm >/dev/null && HAS_HELM=1
ok "using $CTR, $KC$([ $HAS_HELM = 1 ] && echo ', helm' || echo ' (helm not found)')"

# -- 2. Find the running NetStock ----------------------------------------------
step 2 "Finding the running NetStock"
if [ "$KC" = oc ]; then oc whoami >/dev/null 2>&1 || stop "Not logged in to the cluster. Run 'oc login ...' first."
else kubectl version --request-timeout=15s >/dev/null 2>&1 || stop "Cannot reach the cluster with kubectl."; fi

LBL="app.kubernetes.io/name=netstock"
has_dep() { [ -n "$($KC get deployment -n "$1" -l "$LBL" -o name 2>/dev/null)" ]; }
if [ -z "$NAMESPACE" ]; then
  if [ "$KC" = oc ]; then CUR="$(oc project -q 2>/dev/null)"; else CUR="$(kubectl config view --minify -o 'jsonpath={..namespace}' 2>/dev/null)"; fi
  if [ -n "$CUR" ] && has_dep "$CUR"; then NAMESPACE="$CUR"
  else
    ALL="$($KC get deployment -A -l "$LBL" -o 'jsonpath={range .items[*]}{.metadata.namespace}{"\n"}{end}' 2>/dev/null | sort -u)"
    if [ "$(printf '%s' "$ALL" | grep -c .)" = 1 ]; then NAMESPACE="$ALL"
    else
      [ -n "$ALL" ] && { warn "NetStock is installed in more than one namespace:"; printf '        - %s\n' $ALL; }
      read -r -p "      Type the namespace (project) where NetStock runs: " NAMESPACE </dev/tty
    fi
  fi
fi
[ -n "$NAMESPACE" ] || stop "No namespace given."

DEPS="$($KC get deployment -n "$NAMESPACE" -l "$LBL" -o 'jsonpath={range .items[*]}{.metadata.name}{"\t"}{.metadata.labels.app\.kubernetes\.io/instance}{"\t"}{.spec.template.spec.containers[0].image}{"\n"}{end}' 2>&1)" \
  || stop "Could not read deployments in '$NAMESPACE'. $DEPS"
COUNT="$(printf '%s' "$DEPS" | grep -c .)"
[ "$COUNT" -ge 1 ] || stop "No NetStock deployment found in namespace '$NAMESPACE'."
[ "$COUNT" -eq 1 ] || stop "More than one NetStock deployment in '$NAMESPACE' - run again with --namespace and check manually."
IFS=$'\t' read -r DEP RELEASE CURRENT_IMAGE <<< "$DEPS"
LAST="${CURRENT_IMAGE##*/}"
if [[ "$LAST" == *:* ]]; then CURRENT_REPO="${CURRENT_IMAGE%:*}"; CURRENT_TAG="${CURRENT_IMAGE##*:}"
else CURRENT_REPO="$CURRENT_IMAGE"; CURRENT_TAG="latest"; fi
[ -n "$REPOSITORY" ] || REPOSITORY="$CURRENT_REPO"
TARGET="$REPOSITORY:$NEW_TAG"

VIA_HELM=0
[ "$HAS_HELM" = 1 ] && [ -n "$RELEASE" ] && helm status "$RELEASE" -n "$NAMESPACE" >/dev/null 2>&1 && VIA_HELM=1
ok "namespace: $NAMESPACE   deployment: $DEP"
ok "running now: $CURRENT_IMAGE"
if [ "$VIA_HELM" = 1 ]; then ok "managed by: Helm release '$RELEASE'"; else ok "managed by: not a Helm release (probably ArgoCD)"; fi

# -- 3. Confirm ----------------------------------------------------------------
step 3 "Plan"
echo "      1. load   $(basename "$TAR")"
echo "      2. push   $TARGET"
if [ "$VIA_HELM" = 1 ]; then echo "      3. helm upgrade '$RELEASE' to version $NEW_TAG and wait until it is running"
else echo "      3. you then switch the version in ArgoCD (instructions at the end)"; fi
[ "$CURRENT_TAG" = "$NEW_TAG" ] && warn "Note: version $NEW_TAG is already the one running."
echo
warn "Recommended first: back up the database (mongodump). The update does not"
warn "touch the data, but a backup costs one minute."
confirm "Continue with the update?" || stop "Cancelled by user."

# -- 4. Load image -------------------------------------------------------------
step 4 "Loading the image (this can take a minute)"
"$CTR" load -i "$TAR" || stop "$CTR load failed."
"$CTR" tag "$LOCAL_IMAGE" "$TARGET" || stop "Could not tag $LOCAL_IMAGE as $TARGET."
ok "loaded and tagged $TARGET"

# -- 5. Push image -------------------------------------------------------------
step 5 "Pushing to $REPOSITORY"
if ! "$CTR" push "$TARGET"; then
  PUSHED=0
  if [ "$KC" = oc ]; then
    warn "push failed - trying to log in to the registry with your oc session..."
    oc whoami -t 2>/dev/null | "$CTR" login -u "$(oc whoami)" --password-stdin "${REPOSITORY%%/*}" && "$CTR" push "$TARGET" && PUSHED=1
  fi
  if [ "$PUSHED" = 0 ]; then
    HINT=""; [ "$CTR" = podman ] && HINT=" If the registry uses a self-signed certificate: podman push --tls-verify=false $TARGET"
    stop "Could not push to $REPOSITORY. Log in to the registry ($CTR login <registry>) and run again.$HINT"
  fi
fi
ok "image is in the registry"

# -- 6. Switch the running version ---------------------------------------------
if [ "$VIA_HELM" = 0 ]; then
  step 6 "Switch the version in ArgoCD"
  warn "The image is ready. In ArgoCD, set the Helm parameter image.tag = $NEW_TAG"
  warn "(and image.repository = $REPOSITORY if it differs), then press Sync."
  exit 0
fi

step 6 "Upgrading '$RELEASE' (waits until the new version is healthy, up to 10 min)"
if ! helm upgrade "$RELEASE" "$CHART" -n "$NAMESPACE" --reuse-values \
       --set "image.repository=$REPOSITORY" --set "image.tag=$NEW_TAG" --wait --timeout 10m; then
  echo; echo "${c_red}      The new version did not become healthy. Current pods:${c_off}"
  $KC get pods -n "$NAMESPACE" -l "$LBL"
  if confirm "Roll back to the previous version now?"; then
    helm rollback "$RELEASE" -n "$NAMESPACE" --wait --timeout 10m
    stop "Upgrade failed and was rolled back to the previous version."
  fi
  stop "Upgrade failed. To go back later: helm rollback $RELEASE -n $NAMESPACE"
fi

ok "running now: $($KC get deployment "$DEP" -n "$NAMESPACE" -o 'jsonpath={.spec.template.spec.containers[0].image}')"
if [ "$KC" = oc ]; then
  HOST="$(oc get route -n "$NAMESPACE" -l "app.kubernetes.io/instance=$RELEASE" -o 'jsonpath={.items[0].spec.host}' 2>/dev/null)"
  [ -n "$HOST" ] && ok "site: https://$HOST"
fi
echo
echo "${c_green}============================================================${c_off}"
echo "${c_green}  DONE. Open the site and press Ctrl+F5.${c_off}"
echo "${c_green}  Check: the inventory page shows the red reset-stock button.${c_off}"
echo "${c_green}  To undo: helm rollback $RELEASE -n $NAMESPACE${c_off}"
echo "${c_green}============================================================${c_off}"
