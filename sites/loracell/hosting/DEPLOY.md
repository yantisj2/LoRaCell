# Deploy LoRaCell

The simulator and local website work without a hosting account.
The optional container serves the website on port 8080. For a Railway
deployment, supply your own project, service and environment through
the environment variables below. Keep account settings outside Git.

Run these checks from the repository root. Review every listed file,
including untracked files. Stop if the tree includes hidden files, symlinks,
drafts, secrets or anything outside the intended public release.

```sh
make site
make check-site
find sites/loracell/public ! -type d -print | sort
```

To test the production server without publishing, start Docker and run
this loopback-only check from the repository root. The check compares
HTTP responses with the files in the release directory, including the 2G paper,
both archived 1G PDFs, page representations and the image used for shared links.

```sh
(
  set -eu
  stage=$(mktemp -d)
  cp sites/loracell/hosting/Dockerfile sites/loracell/hosting/default.conf "$stage/"
  cp -R sites/loracell/public "$stage/"
  image=$(docker build -q --network=none "$stage")
  server=$(docker run --rm -d -p 127.0.0.1::8080 "$image")
  trap 'docker stop "$server" >/dev/null' EXIT
  port=$(docker port "$server" 8080/tcp | cut -d: -f2)
  curl -fsS --retry 5 --retry-connrefused "http://127.0.0.1:$port/healthz"
  python3.11 -B sites/loracell/hosting/verify_release.py "$port" --public "$stage/public"
)
```

To publish the reviewed tree, stage only the server configuration and
public files outside the checkout. The container listens on port 8080.
Keep the project, service and environment explicit.

```sh
(
  set -eu
  stage=$(mktemp -d)
  cp sites/loracell/hosting/Dockerfile sites/loracell/hosting/default.conf "$stage/"
  cp -R sites/loracell/public "$stage/"
  cd "$stage"
  railway up --project "${RAILWAY_PROJECT_ID:?}" \
    --service "${RAILWAY_SERVICE_ID:?}" \
    --environment "${RAILWAY_ENVIRONMENT:?}" --ci
)
```

Once Railway reports success, compare the public site with the release
from the repository root. Set SITE_URL to the deployed HTTPS origin
without a trailing slash. Inspect any difference before proceeding.

```sh
(
  set -eu
  cd sites/loracell/public
  received=$(mktemp -d)
  curl -fsS --compressed "${SITE_URL:?}/" -o "$received/home"
  cmp index.html "$received/home"
  find . -type f -print | while IFS= read -r file; do
    curl -fsS --compressed "$SITE_URL/${file#./}" -o "$received/file"
    cmp "$file" "$received/file"
  done
)
```

The production host must keep the negotiated formats separate. Confirm the
default homepage returns HTML after fetching `/?format=markdown` and
`/?format=json`. Check `/robots.txt`, `/sitemap.xml`, `/results.json`,
`/llms.txt`, the current paper and the social card through the public hostname.
Use the LoRaCell domain’s own verification settings for any search-console
submission. Local tests cannot confirm crawler access or indexing.

For recovery, redeploy the last verified release from this service's
Railway deployment history, then check it against the corresponding files.
