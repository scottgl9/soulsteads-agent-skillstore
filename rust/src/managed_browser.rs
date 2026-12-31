//! Managed dashboard transport. Read the whole envelope before validating
//! the grant, then resolve the registry role again in the dispatch worker.
use super::*;
#[path = "../vendor/managed-sign-in/managed.rs"]
mod managed;
use managed::{private_response, Managed};

pub(super) struct Dashboard {
    client: Managed,
    root: std::path::PathBuf,
}

impl Dashboard {
    pub(super) fn load(root: &std::path::Path) -> io::Result<Option<Self>> {
        let origin = std::env::var("SKILLSTORE_HTTPS_ORIGIN").unwrap_or_default();
        let client = Managed::load(root, &origin, None)?;
        if client.is_none() && !origin.is_empty() {
            return Err(io::Error::other("managed Skillstore profile is missing"));
        }
        Ok(client.map(|client| Self {
            client,
            root: root.to_owned(),
        }))
    }

    pub(super) async fn respond(
        &self,
        request: Request<Incoming>,
        assets: Option<fn(&str) -> Option<StaticAsset>>,
        handler: Arc<BrowserHandler>,
        slots: Arc<Semaphore>,
    ) -> Reply {
        let headers = request.headers().clone();
        let uri = request.uri().clone();
        let method = request.method().clone();
        let path = uri.path_and_query().map_or("", |p| p.as_str());
        if headers.contains_key(AUTHORIZATION) {
            return browser_forbidden("use Manager sign-in");
        }
        let logout = method == Method::POST && path == "/v1/browser/logout";
        let rpc = if method == Method::POST && path == "/v1/browser/rpc" {
            match read_rpc(request).await {
                Ok(value) => Some(value),
                Err(response) => return response,
            }
        } else if method == Method::GET || logout {
            None
        } else {
            return browser_forbidden("use Manager sign-in");
        };
        let handle = match self
            .client
            .enter(&headers, &uri, &method, "/", logout, |account| {
                crate::access_tokens::managed_actor(&self.root, account)
                    .map_err(|_| StatusCode::FORBIDDEN)?;
                Ok(format!("{}:{account}", uuid::Uuid::new_v4().simple()))
            })
            .await
        {
            Ok(handle) => handle,
            Err(reply) => {
                let (parts, body) = private_response(reply).into_parts();
                let Ok(body) = axum::body::to_bytes(body, 16384).await else {
                    return internal_error();
                };
                return Response::from_parts(parts, Full::new(body));
            }
        };
        let Some((selector, account)) = handle.split_once(':') else {
            return internal_error();
        };
        if method == Method::GET {
            return match assets.and_then(|find| find(path)) {
                Some(asset) if crate::access_tokens::managed_actor(&self.root, account).is_ok() => {
                    let mut response = asset_reply(asset);
                    if asset.content_type == "text/html" {
                        let html = String::from_utf8_lossy(asset.bytes).replacen(
                            "<html ",
                            &format!("<html data-manager=\"{selector}\" "),
                            1,
                        );
                        *response.body_mut() = Full::new(Bytes::from(html));
                    }
                    response
                }
                _ => browser_forbidden("dashboard unavailable"),
            };
        }
        if single_header(&headers, SESSION_HEADER) != Ok(Some(selector))
            || !matches!(
                single_header(&headers, "sec-fetch-site"),
                Ok(None | Some("same-origin"))
            )
        {
            return browser_forbidden("session changed");
        }
        if logout {
            self.client.logout(&headers).await;
            return reply(StatusCode::OK, &json!({"ok":true}));
        }
        let Some((method, params)) = rpc else {
            return internal_error();
        };
        let account = account.to_owned();
        run_dispatch(
            slots,
            move || {
                handler(BrowserRequest::Managed {
                    account,
                    method,
                    params,
                })
            },
            |result| browser_reply(result, COOKIE_PREFIX),
        )
        .await
    }
}
