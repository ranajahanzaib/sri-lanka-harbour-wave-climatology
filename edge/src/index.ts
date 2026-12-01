interface Env {
  ATLAS_DATA: R2Bucket;
}

const VERSION_PATTERN = /^r[0-9a-f]{12}-[0-9a-f]{12}$/;
const ASSETS: Record<string, string> = {
  "atlas.json": "application/json; charset=utf-8",
  "sri-lanka-boundary.geojson": "application/geo+json; charset=utf-8",
};
const cors = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Methods": "GET, HEAD, OPTIONS",
  "Access-Control-Allow-Headers": "If-None-Match, Range",
  "Access-Control-Expose-Headers":
    "ETag, Content-Length, Content-Range, Accept-Ranges",
};

function json(body: unknown, status = 200, cache = "no-store") {
  return new Response(JSON.stringify(body), {
    status,
    headers: {
      ...cors,
      "Content-Type": "application/json; charset=utf-8",
      "Cache-Control": cache,
    },
  });
}

function withCors(response: Response): Response {
  const headers = new Headers(response.headers);
  for (const [key, value] of Object.entries(cors)) headers.set(key, value);
  return new Response(response.body, {
    status: response.status,
    statusText: response.statusText,
    headers,
  });
}

export default {
  async fetch(request: Request, env: Env): Promise<Response> {
    const url = new URL(request.url);
    if (request.method === "OPTIONS")
      return new Response(null, { status: 204, headers: cors });
    if (request.method !== "GET" && request.method !== "HEAD") {
      return json({ error: "method_not_allowed" }, 405, "no-store");
    }
    if (url.pathname === "/health") {
      return json({ status: "ok", service: "littoral-edge" }, 200, "no-store");
    }
    if (url.pathname === "/v1/manifest") {
      const object = await env.ATLAS_DATA.get("current/manifest.json");
      if (!object)
        return json({ error: "dataset_not_published" }, 503, "no-store");
      const headers = new Headers(cors);
      object.writeHttpMetadata(headers);
      headers.set("Content-Type", "application/json; charset=utf-8");
      headers.set(
        "Cache-Control",
        "public, max-age=60, s-maxage=60, stale-while-revalidate=300",
      );
      headers.set("ETag", object.httpEtag);
      if (
        request.headers
          .get("If-None-Match")
          ?.split(/\s*,\s*/)
          .includes(object.httpEtag)
      ) {
        return new Response(null, { status: 304, headers });
      }
      return new Response(request.method === "HEAD" ? null : object.body, {
        headers,
      });
    }

    const match = url.pathname.match(/^\/v1\/data\/([^/]+)\/([^/]+)$/);
    if (!match) return json({ error: "not_found" }, 404, "no-store");
    const [, version, asset] = match;
    const contentType = ASSETS[asset];
    if (!VERSION_PATTERN.test(version) || !contentType)
      return json({ error: "not_found" }, 404, "no-store");

    const isRange = request.headers.has("Range");
    const ifRange = request.headers.get("If-Range");
    const cacheKey = new Request(
      `${url.origin}/__r2_cache/${version}/${asset}`,
    );
    const cache = caches.default;
    if (
      request.method === "GET" &&
      !isRange &&
      !request.headers.has("If-None-Match")
    ) {
      const hit = await cache.match(cacheKey);
      if (hit) return withCors(hit);
    }

    const shouldRange = isRange && !ifRange;
    const object = await env.ATLAS_DATA.get(
      `versions/${version}/${asset}`,
      shouldRange ? { range: request.headers } : undefined,
    );
    if (!object) return json({ error: "asset_not_found" }, 404, "no-store");
    if (
      !shouldRange &&
      request.headers
        .get("If-None-Match")
        ?.split(/\s*,\s*/)
        .includes(object.httpEtag)
    ) {
      return new Response(null, {
        status: 304,
        headers: {
          ...cors,
          ETag: object.httpEtag,
          "Cache-Control": "public, max-age=86400, s-maxage=86400, immutable",
        },
      });
    }

    const headers = new Headers(cors);
    object.writeHttpMetadata(headers);
    headers.set("Content-Type", contentType);
    headers.set("ETag", object.httpEtag);
    headers.set("Accept-Ranges", "bytes");
    headers.set(
      "Cache-Control",
      "public, max-age=86400, s-maxage=86400, immutable",
    );
    let status = 200;
    if (object.range) {
      const offset =
        "suffix" in object.range
          ? object.size - object.range.suffix
          : (object.range.offset ?? 0);
      const length =
        "suffix" in object.range
          ? object.range.suffix
          : (object.range.length ?? object.size - offset);
      headers.set(
        "Content-Range",
        `bytes ${offset}-${offset + length - 1}/${object.size}`,
      );
      headers.set("Content-Length", String(length));
      status = 206;
    } else {
      headers.set("Content-Length", String(object.size));
    }
    const response = new Response(
      request.method === "HEAD" ? null : object.body,
      { status, headers },
    );
    if (request.method === "GET" && !isRange && status === 200)
      await cache.put(cacheKey, response.clone());
    return response;
  },
} satisfies ExportedHandler<Env>;
