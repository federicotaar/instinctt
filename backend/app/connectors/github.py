from __future__ import annotations

from urllib.parse import quote, urlencode

from .base import Action, Connector, ConnectorError

_REPO = r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+"


class GitHub(Connector):
    name = "github"
    label = "GitHub"
    token_env = "ATLAS_GITHUB_TOKEN"
    free_note = "API gratuita (token personale)"
    actions = {
        "list_issues": Action("list_issues", "Issue aperte di un repo",
                              params={"repo": "owner/nome", "limit": "max risultati"},
                              required=("repo",)),
        "list_pulls": Action("list_pulls", "Pull request aperte di un repo",
                             params={"repo": "owner/nome", "limit": "max risultati"},
                             required=("repo",)),
        "comment": Action("comment", "Scrive un commento su una issue o PR",
                          write=True,
                          params={"repo": "owner/nome", "number": "numero",
                                  "body": "testo"},
                          required=("repo", "number", "body")),
        "create_issue": Action("create_issue", "Apre una issue in un repo",
                               write=True,
                               params={"repo": "owner/nome", "title": "titolo",
                                       "body": "testo (facoltativo)"},
                               required=("repo", "title")),
        "close_issue": Action("close_issue", "Chiude una issue", write=True,
                              params={"repo": "owner/nome", "number": "numero",
                                      "reason": "completed o not_planned (facoltativo)"},
                              required=("repo", "number")),
        "label_issue": Action("label_issue", "Aggiunge etichette a una issue o PR",
                              write=True,
                              params={"repo": "owner/nome", "number": "numero",
                                      "labels": "etichette separate da virgola"},
                              required=("repo", "number", "labels")),
    }

    def _run(self, action, args, token, http, env):
        h = {"Authorization": f"Bearer {token}",
             "Accept": "application/vnd.github+json",
             "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "instinctt"}
        repo = self.check(args["repo"], _REPO, "repo")
        base = f"https://api.github.com/repos/{quote(repo, safe='/')}"
        if action in ("list_issues", "list_pulls"):
            path = "issues" if action == "list_issues" else "pulls"
            q = urlencode({"state": "open", "per_page": self.limit(args)})
            st, body = http("GET", f"{base}/{path}?{q}", h, None)
            items = self.ok(st, body, f"GitHub {path}")
            return [{"numero": i.get("number"), "titolo": i.get("title"),
                     "autore": (i.get("user") or {}).get("login"),
                     "url": i.get("html_url")}
                    for i in items if action == "list_pulls" or "pull_request" not in i]
        if action == "create_issue":
            issue = {"title": str(args["title"])[:250]}
            if args.get("body"):
                issue["body"] = str(args["body"])[:60000]
            st, body = http("POST", f"{base}/issues", h, issue)
            res = self.ok(st, body, "GitHub issue")
            return {"numero": res.get("number"), "url": res.get("html_url")}
        number = self.check(args["number"], r"\d{1,9}", "numero")
        if action == "close_issue":
            patch = {"state": "closed"}
            if args.get("reason"):
                patch["state_reason"] = self.check(args["reason"],
                                                   r"completed|not_planned", "reason")
            st, body = http("PATCH", f"{base}/issues/{number}", h, patch)
            res = self.ok(st, body, "GitHub chiusura issue")
            return {"chiusa": res.get("state") == "closed",
                    "numero": res.get("number"), "url": res.get("html_url")}
        if action == "label_issue":
            labels = [self.check(lb.strip(), r"[A-Za-z0-9 _.:/-]{1,50}", "label")
                      for lb in str(args["labels"]).split(",") if lb.strip()]
            if not labels:
                raise ConnectorError("labels: almeno un'etichetta valida")
            st, body = http("POST", f"{base}/issues/{number}/labels", h,
                            {"labels": labels})
            res = self.ok(st, body, "GitHub etichette")
            return {"etichette": [lb.get("name") for lb in (res or [])]}
        st, body = http("POST", f"{base}/issues/{number}/comments", h,
                        {"body": str(args["body"])})
        res = self.ok(st, body, "GitHub commento")
        return {"commento": res.get("html_url")}
