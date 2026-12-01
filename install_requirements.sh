#!/usr/bin/env bash
# Install the dependencies of PTPlot with uv.
# This creates the virtualenv ./.venv, installs the locked dependencies to it,
# installs PTPlot itself there in editable mode,
# generates the reference data of the fluid solver of PTtools,
# and regenerates the cached DBPL fit of GH21dbpl.
#
# Usage: ./install_requirements.sh [--update-pttools] [UV_SYNC_ARGS...]
#   --update-pttools  Update the PTtools commit in pyproject.toml to the latest commit
#                     of the PTtools dev branch before installing.
# The other arguments are passed to "uv sync".
set -eu

SCRIPT_DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" &> /dev/null && pwd )"
PYPROJECT="${SCRIPT_DIR}/pyproject.toml"
PTTOOLS_REPO="https://github.com/CFT-HY/pttools.git"
PTTOOLS_BRANCH="dev"

UPDATE_PTTOOLS=false
UV_ARGS=()
for arg in "$@"; do
  if [ "${arg}" = "--update-pttools" ]; then
    UPDATE_PTTOOLS=true
  else
    UV_ARGS+=("${arg}")
  fi
done
# Resolve the environment that uv syncs to, so that the cleanup below is applied
# to the same environment, regardless of where it is located.
VENV="${UV_PROJECT_ENVIRONMENT:-${SCRIPT_DIR}/.venv}"

# Find the site-packages directory of the environment, if the environment exists.
site_packages() {
  local dir
  for dir in "${VENV}"/lib/python*/site-packages "${VENV}"/Lib/site-packages; do
    if [ -d "${dir}" ]; then
      echo "${dir}"
      return
    fi
  done
}

# Find the Git commit of the installed PTtools, if it's installed from Git.
# uv records the source of such a package in its direct_url.json.
pttools_commit() {
  local sp file
  sp="$(site_packages)"
  if [ -z "${sp}" ]; then
    return
  fi
  for file in "${sp}"/pttools_gw-*.dist-info/direct_url.json; do
    if [ -f "${file}" ]; then
      sed -n 's/.*"commit_id"[[:space:]]*:[[:space:]]*"\([0-9a-fA-F]*\)".*/\1/p' "${file}"
      return
    fi
  done
}

# Find the date and time of a PTtools commit.
# The commit is searched for in the Git repositories of the uv cache,
# which contain the commits that uv has installed, and in the local PTtools repository ../pttools.
pttools_commit_date() {
  local commit="$1"
  local repo
  if [ -z "${commit}" ]; then
    return
  fi
  for repo in "$(uv cache dir)"/git-v0/db/* "${SCRIPT_DIR}/../pttools"; do
    if [ -d "${repo}" ] && git -C "${repo}" show -s --format="%ci" "${commit}" 2> /dev/null; then
      return
    fi
  done
  echo "unknown date"
}

# Numba stores its cache in the __pycache__ directories next to the source files,
# or in NUMBA_CACHE_DIR, if it's set.
# These files are not tracked by uv, and are therefore not removed when the package is updated.
clear_numba_cache() {
  local package="$1"
  local sp
  sp="$(site_packages)"
  if [ -n "${sp}" ] && [ -d "${sp}/${package}" ]; then
    echo "Clearing the Numba cache of ${package} in ${sp}."
    find "${sp}/${package}" -type f \( -name "*.nbi" -o -name "*.nbc" \) -delete
  fi
  if [ -n "${NUMBA_CACHE_DIR:-}" ] && [ -d "${NUMBA_CACHE_DIR}" ]; then
    echo "Clearing the Numba cache of ${package} in ${NUMBA_CACHE_DIR}."
    find "${NUMBA_CACHE_DIR}" -type f -path "*${package}*" \( -name "*.nbi" -o -name "*.nbc" \) -delete
  fi
}

# Update the "rev" of pttools-gw in [tool.uv.sources] of pyproject.toml
# to the latest commit of the PTtools dev branch.
update_pttools_rev() {
  local new_rev old_rev
  new_rev="$(git ls-remote "${PTTOOLS_REPO}" "refs/heads/${PTTOOLS_BRANCH}" | cut -f1)"
  if ! [[ "${new_rev}" =~ ^[0-9a-f]{40}$ ]]; then
    echo "Could not get the latest commit of the PTtools ${PTTOOLS_BRANCH} branch." >&2
    exit 1
  fi
  old_rev="$(sed -n 's/^pttools-gw[[:space:]]*=.*rev[[:space:]]*=[[:space:]]*"\([0-9a-fA-F]*\)".*/\1/p' "${PYPROJECT}")"
  if [ -z "${old_rev}" ]; then
    echo "Could not find the rev of pttools-gw in ${PYPROJECT}." >&2
    exit 1
  fi
  if [ "${old_rev}" = "${new_rev}" ]; then
    echo "PTtools is already pinned to the latest commit of the ${PTTOOLS_BRANCH} branch: ${new_rev}"
    return
  fi
  echo "Updating the PTtools commit in pyproject.toml from ${old_rev} to ${new_rev}."
  # The backup suffix makes this work with both GNU and BSD sed.
  sed -i.bak "/^pttools-gw[[:space:]]*=/s/${old_rev}/${new_rev}/" "${PYPROJECT}"
  rm "${PYPROJECT}.bak"
}

if [ "${UPDATE_PTTOOLS}" = true ]; then
  update_pttools_rev
fi

# uv keys the packages that are installed from Git by their commit,
# and therefore it reinstalls PTtools when the commit in pyproject.toml is changed,
# even if the version number stays the same.
COMMIT_BEFORE="$(pttools_commit)"

echo "Installing to ${VENV}"
uv sync --project "${SCRIPT_DIR}" ${UV_ARGS[@]+"${UV_ARGS[@]}"}

COMMIT_AFTER="$(pttools_commit)"
if [ "${COMMIT_BEFORE}" != "${COMMIT_AFTER}" ]; then
  echo "PTtools was updated from \"${COMMIT_BEFORE:-none}\" to \"${COMMIT_AFTER:-none}\"."
  if [ -n "${COMMIT_BEFORE}" ]; then
    echo "  Old commit: $(pttools_commit_date "${COMMIT_BEFORE}")"
  fi
  if [ -n "${COMMIT_AFTER}" ]; then
    echo "  New commit: $(pttools_commit_date "${COMMIT_AFTER}")"
  fi
  clear_numba_cache pttools
fi

# The reference data of the fluid solver of PTtools is not included in the package, but generated on first use.
# Generating it here prevents the unit tests from having to generate it.
# If the data already exists, it's only loaded.
echo "Generating the reference data of the fluid solver of PTtools, if it does not exist yet."
# This is not run with "python -m pttools.bubble.fluid_reference",
# as pttools.bubble imports the module before it would be run as __main__, which results in a RuntimeWarning.
uv run --project "${SCRIPT_DIR}" --no-sync python -c \
  "from pttools.bubble.fluid_reference import ref; from pttools.logging import setup_logging; setup_logging(); ref()"

# The cached DBPL fit of GH21dbpl is removed, as it may have been computed with a different version of PTPlot or PTtools.
# It's then generated here, as otherwise each process of the unit tests would have to generate it.
GH21DBPL_FIT="${SCRIPT_DIR}/ptplot/science/spectrum/gh21dbpl_fit.npz"
if [ -f "${GH21DBPL_FIT}" ]; then
  echo "Removing the cached GH21dbpl fit ${GH21DBPL_FIT}."
  rm "${GH21DBPL_FIT}"
fi
echo "Fitting the GH21dbpl parameters to the SSM spectra."
uv run --project "${SCRIPT_DIR}" --no-sync python -c \
  "from ptplot.science.spectrum.gh21dbpl_fit import cached_dbpl_fit; from pttools.logging import setup_logging; setup_logging(); cached_dbpl_fit()"
