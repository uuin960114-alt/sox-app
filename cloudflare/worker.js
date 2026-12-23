// Cloudflare Worker — SOX 채팅 프록시 + "지금 새로고침" 트리거 (v32.2)
// ---------------------------------------------------------------------------
// 필요한 Secret / Variable (Settings → Variables and Secrets):
//   DEEPSEEK_API_KEY (Secret)  : DeepSeek API 키
//   GITHUB_TOKEN     (Secret)  : GitHub fine-grained 토큰 (Permissions → Actions: Read and write)
//   GITHUB_OWNER     (Text)    : GitHub 아이디 (예: uuin960114-alt)
//   GITHUB_REPO      (Text)    : 저장소 이름 (예: sox-app)
//   (선택) GITHUB_WORKFLOW = daily.yml, GITHUB_BRANCH = main
//
// 경로:
//   POST /          : DeepSeek 채팅 (요청 {messages, memory, context} → 응답 {reply})
//   POST /refresh   : GitHub Actions workflow_dispatch → 응답 {ok:true}
//   GET  ...        : {"error":"POST only"}
//
// 배포 후 Worker URL (예: https://sox-chat.xxxxx.workers.dev)을
// 아이폰 앱의 "💬 대화" 탭 상단 입력칸에 붙여넣고 저장하세요.
// ---------------------------------------------------------------------------

const CORS = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Headers": "content-type",
  "Access-Control-Allow-Methods": "POST, OPTIONS",
};

function json(obj, status = 200) {
  return new Response(JSON.stringify(obj), {
    status,
    headers: { ...CORS, "Content-Type": "application/json; charset=utf-8" },
  });
}

export default {
  async fetch(request, env) {
    if (request.method === "OPTIONS") return new Response(null, { headers: CORS });
    if (request.method !== "POST") return json({ error: "POST only" }, 405);

    // v32.2: 지금 새로고침 — GitHub Actions를 깨워서 다시 계산시킨다
    const url = new URL(request.url);
    if (url.pathname === "/refresh") {
      if (!env.GITHUB_TOKEN || !env.GITHUB_OWNER || !env.GITHUB_REPO) {
        return json({ error: "GITHUB_TOKEN / GITHUB_OWNER / GITHUB_REPO secret이 필요합니다" }, 500);
      }
      try {
        const r = await fetch(
          `https://api.github.com/repos/${env.GITHUB_OWNER}/${env.GITHUB_REPO}/actions/workflows/${env.GITHUB_WORKFLOW || "daily.yml"}/dispatches`,
          {
            method: "POST",
            headers: {
              "Accept": "application/vnd.github+json",
              "Authorization": `Bearer ${env.GITHUB_TOKEN}`,
              "X-GitHub-Api-Version": "2022-11-28",
              "User-Agent": "sox-worker",
            },
            body: JSON.stringify({ ref: env.GITHUB_BRANCH || "main" }),
          }
        );
        if (!r.ok) return json({ error: `GitHub workflow dispatch 실패 (${r.status})` }, 502);
        return json({ ok: true });
      } catch (e) {
        return json({ error: String(e) }, 500);
      }
    }

    if (!env.DEEPSEEK_API_KEY) return json({ error: "DEEPSEEK_API_KEY secret이 설정되지 않음" }, 500);

    let body;
    try { body = await request.json(); } catch { return json({ error: "bad json" }, 400); }

    const messages = Array.isArray(body.messages) ? body.messages : [];
    const memory = typeof body.memory === "string" ? body.memory : "";
    const ctx = (body.context && typeof body.context === "object") ? body.context : {};

    const ctxBrief = {
      updated: ctx.updated, price: ctx.price, trough2: ctx.trough2,
      elapsed: ctx.elapsed, rallyDaysEst: ctx.rallyDaysEst,
      returnPct: ctx.actualReturnPct,
      targets: ctx.targets, scenarios: ctx.scenarios, burst: ctx.burst,
      judgment: ctx.judgment, topVerdict: ctx.topVerdict,
      breadth: ctx.breadth, rsi: ctx.rsi, vix: ctx.vix, vixTerm: ctx.vixTerm, cmf: ctx.cmf,
      tier: ctx.tier, candle: ctx.candle, top3: ctx.top3,
      ai: ctx.ai ? String(ctx.ai).slice(0, 5000) : "",
    };

    const system = [
      "당신은 SOX(필라델피아 반도체지수) 분석가입니다.",
      "아래의 '사용자 추론 프레임워크'와 '오늘 데이터'를 근거로 한국어로 간결하게 답하세요.",
      "확실한 것은 확실하다고, 추정은 추정이라고 표시하고, 표본이 작다는 한계를 인정하세요.",
      "수치를 인용할 때는 근거(프레임워크 또는 오늘 데이터)를 함께 밝히세요.",
      "",
      "## 사용자 추론 프레임워크 (대화 기반)",
      memory.slice(0, 14000),
      "",
      "## 오늘 데이터 (JSON)",
      JSON.stringify(ctxBrief, null, 2),
    ].join("\n");

    const payload = {
      model: "deepseek-chat",
      messages: [
        { role: "system", content: system },
        ...messages.map(m => ({ role: m.role, content: String(m.content || "") })),
      ],
      temperature: 0.4,
      max_tokens: 1400,
    };

    try {
      const r = await fetch("https://api.deepseek.com/chat/completions", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "Authorization": `Bearer ${env.DEEPSEEK_API_KEY}`,
        },
        body: JSON.stringify(payload),
      });
      const data = await r.json();
      if (!r.ok) return json({ error: data?.error?.message || `DeepSeek HTTP ${r.status}` }, 502);
      const reply = data?.choices?.[0]?.message?.content || "(응답 없음)";
      return json({ reply });
    } catch (e) {
      return json({ error: String(e) }, 500);
    }
  },
};
