import { createClient } from "npm:@supabase/supabase-js@2.43.4";
import { S3Client, PutObjectCommand } from "npm:@aws-sdk/client-s3@3.450.0";

const CONFIG = {
  PYTHON_API_BASE: "https://botilito.lordalexand.dev/imageanalysis",
  OPENROUTER_URL: "https://openrouter.ai/api/v1",
  MODEL: "google/gemini-2.5-flash",
  LLM_RETRIES: 2,
  PROMPTS_URL: "https://mdkswlgcqsmgfmcuorxq.supabase.co/storage/v1/object/public/prompts/prompts.json",
  R2: {
    region: "auto",
    endpoint: `https://${Deno.env.get("R2_ACCOUNT_ID")}.r2.cloudflarestorage.com`,
    credentials: { accessKeyId: Deno.env.get("R2_ACCESS_KEY_ID") || "", secretAccessKey: Deno.env.get("R2_SECRET_ACCESS_KEY") || "" },
    bucket: Deno.env.get("R2_BUCKET_NAME") || "",
    publicUrl: Deno.env.get("R2_PUBLIC_URL") || ""
  }
};

const corsHeaders = {
  'Access-Control-Allow-Origin': '*',
  'Access-Control-Allow-Methods': 'POST, GET, OPTIONS',
  'Access-Control-Allow-Headers': 'Content-Type, Authorization, apikey, x-client-info'
};

const supabaseAdmin = createClient(
  Deno.env.get('SUPABASE_URL')!, Deno.env.get('SUPABASE_SERVICE_ROLE_KEY')!,
  { auth: { autoRefreshToken: false, persistSession: false } }
);

async function proxyChunkToPython(uploadId: string, index: number, chunk: Uint8Array) {
  const formData = new FormData();
  formData.append('upload_id', uploadId);
  formData.append('chunk_index', index.toString());
  formData.append('chunk_data', new Blob([chunk]), 'chunk.bin');

  const res = await fetch(`${CONFIG.PYTHON_API_BASE}/upload/chunk`, { method: 'POST', body: formData });
  if (!res.ok) throw new Error(await res.text());
  return await res.json();
}

async function getAiConfig() {
  try {
    const res = await fetch(CONFIG.PROMPTS_URL, { headers: { 'Cache-Control': 'no-cache' } });
    if (res.ok) return await res.json();
  } catch (e) {}
  return null;
}

async function callOpenRouter(prompt: string): Promise<any> {
  const apiKey = Deno.env.get('OPENROUTER_API_KEY');
  if (!apiKey) return null;
  try {
    const res = await fetch(`${CONFIG.OPENROUTER_URL}/chat/completions`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'Authorization': `Bearer ${apiKey}` },
      body: JSON.stringify({
        model: CONFIG.MODEL, messages: [{ role: 'user', content: prompt }],
        response_format: { type: 'json_object' }
      })
    });
    if (!res.ok) return null;
    const data = await res.json();
    const content = data.choices?.[0]?.message?.content || "{}";
    return JSON.parse(content.replace(/^```json/, '').replace(/```$/, '').trim());
  } catch (e) { return null; }
}

async function generateForensicReport(rawResult: any) {
  const summary = rawResult.summary;
  const frames = rawResult.details || [];
  const algoScores: Record<string, number> = {};
  frames.forEach((f: any) => {
    f.insights.forEach((i: any) => {
      if (i.type === 'classic_algo') {
        const current = algoScores[i.algo] || 0;
        if (Number(i.value) > current) algoScores[i.algo] = Number(i.value);
      }
    });
  });
  const technicalContext = `Global Score: ${summary.global_score}\nVerdict: ${summary.global_verdict}\nScores: ${JSON.stringify(algoScores)}`;
  const config = await getAiConfig();
  const template = config?.prompts?.forgeryAnalysis?.personaGoal_es?.prompt;
  if (!template) return null;
  return await callOpenRouter(template.replace('{technical_data}', technicalContext));
}

async function saveToDocuments(userId: string, jobData: any) {
  const forensicResult = JSON.parse(JSON.stringify(jobData.result));
  const summary = forensicResult.summary;
  const score = summary.global_score || 0;
  const verdict = summary.global_verdict || "UNKNOWN";
  const fileHash = jobData.image_hash || "unknown_hash";
  const aiReport = await generateForensicReport(forensicResult);
  if (aiReport) forensicResult.ai_analysis = aiReport;
  const textSummary = aiReport?.level_3_verdict?.user_explanation || `Verdict: ${verdict}`;

  const { data: newCase } = await supabaseAdmin.from('cases').insert({ 
    summary: textSummary, metadata: { type: "forensic_case", verdict, score },
    case_judgement: { final_verdict: verdict, confidence_score: score, ai_explanation: aiReport?.level_3_verdict }
  }).select('id').single();
  if (!newCase) return;

  const docPayload = {
    id: jobData.id, source_id: jobData.python_job_id, source_table: "forgery_jobs",
    case_id: newCase.id, title: `Análisis Forense: ${verdict}`, url: `forensic://${fileHash}`,
    content: `Reporte: ${verdict} (${score}). IA: ${JSON.stringify(aiReport?.level_2_integration || "N/A")}.`,
    summary: textSummary, created_at: jobData.created_at, updated_at: new Date().toISOString(),
    owner_id: userId, reported_by: userId,
    metadata: {
      is_forensic: true, doc_type: "forensic_report", theme: "Digital Forensics",
      classification_labels: { [verdict]: score }, summaryBotilito: textSummary, file_hash: fileHash, ai_generated: !!aiReport
    },
    result: forensicResult, ingestion_status: "completed"
  };
  await supabaseAdmin.from('documents_vectors').upsert(docPayload);
}

Deno.serve(async (req) => {
  if (req.method === 'OPTIONS') return new Response("ok", { headers: corsHeaders });
  const url = new URL(req.url);

  try {
    const authHeader = req.headers.get('Authorization');
    if (!authHeader) throw new Error("Missing Authorization");
    const token = authHeader.replace('Bearer ', '');
    const { data: { user }, error: authError } = await supabaseAdmin.auth.getUser(token);
    if (authError || !user) return new Response("Unauthorized", { status: 401, headers: corsHeaders });

    // --- CHUNKED UPLOAD SESSION ---
    if (req.method === 'POST' && url.pathname.endsWith('/upload_session')) {
      const body = await req.json();
      const { action } = body;

      if (action === 'init') {
        const { filename, total_chunks, total_size, file_hash, use_cache = true } = body;
        if (use_cache && file_hash) {
          const { data: cachedJob } = await supabaseAdmin.from('forgery_jobs')
            .select('*').eq('image_hash', file_hash).eq('status', 'completed').maybeSingle();
          
          if (cachedJob) {
             const { data: newJob } = await supabaseAdmin.from('forgery_jobs').insert({
               user_id: user.id, status: 'completed', image_hash: file_hash,
               result: cachedJob.result, python_job_id: cachedJob.python_job_id,
               created_at: new Date().toISOString(), completed_at: new Date().toISOString()
             }).select('id').single();
            return new Response(JSON.stringify({ status: 'cached', job_id: newJob.id, result: cachedJob.result }), { headers: corsHeaders });
          }
        }
        const pyRes = await fetch(`${CONFIG.PYTHON_API_BASE}/upload/init`, {
          method: 'POST', headers: {'Content-Type': 'application/json'},
          body: JSON.stringify({ filename, total_chunks, total_size, file_hash })
        });
        const data = await pyRes.json();
        return new Response(JSON.stringify(data), { headers: corsHeaders });
      }

      if (action === 'chunk') {
        const { upload_id, chunk_index, chunk_b64 } = body;
        const binaryChunk = Uint8Array.from(atob(chunk_b64), c => c.charCodeAt(0));
        await proxyChunkToPython(upload_id, chunk_index, binaryChunk);
        return new Response(JSON.stringify({ status: "ok", index: chunk_index }), { headers: corsHeaders });
      }

      if (action === 'finish') {
        const { upload_id, file_hash } = body;
        const pyRes = await fetch(`${CONFIG.PYTHON_API_BASE}/upload/complete`, {
          method: 'POST', headers: {'Content-Type': 'application/json'},
          body: JSON.stringify({ upload_id, file_hash })
        });
        if (!pyRes.ok) throw new Error(await pyRes.text());
        const { job_id } = await pyRes.json();
        const { data: dbJob } = await supabaseAdmin.from('forgery_jobs').insert({
          user_id: user.id, status: 'processing', python_job_id: job_id, image_hash: file_hash,
          created_at: new Date().toISOString()
        }).select('id').single();
        return new Response(JSON.stringify({ job_id: dbJob.id, status: "processing" }), { headers: corsHeaders });
      }
    }

    // --- GET STATUS ---
    if (req.method === 'GET' && url.pathname.includes('/status/')) {
      const dbId = url.pathname.split('/status/')[1];
      const { data: job } = await supabaseAdmin.from('forgery_jobs').select('*').eq('id', dbId).single();
      if (!job) return new Response(JSON.stringify({error: "Not Found"}), { status: 404, headers: corsHeaders });

      if (job.status === 'processing' && job.python_job_id) {
        try {
          const pyRes = await fetch(`${CONFIG.PYTHON_API_BASE}/status/${job.python_job_id}`);
          if (pyRes.ok) {
            const pyData = await pyRes.json();
            if (pyData.status === 'completed') {
              const frames = pyData.result;
              const maxScore = Math.max(...frames.map((f:any) => f.max_score||0));
              const verdict = maxScore > 0.65 ? "TAMPERED" : (maxScore > 0.4 ? "SUSPICIOUS" : "CLEAN");
              const finalResult = { summary: { global_score: maxScore, global_verdict: verdict, frames_analyzed: frames.length }, details: frames };
              const { data: updatedJob } = await supabaseAdmin.from('forgery_jobs').update({
                status: 'completed', result: finalResult, completed_at: new Date().toISOString()
              }).eq('id', dbId).select().single();
              if (updatedJob && updatedJob.user_id) saveToDocuments(updatedJob.user_id, updatedJob).catch(e => console.error("Doc Sync Error:", e));
              return new Response(JSON.stringify({ ...updatedJob, status: "completed" }), { headers: corsHeaders });
            }
            if (pyData.status === 'failed') {
               await supabaseAdmin.from('forgery_jobs').update({ status: 'failed', error: pyData.error }).eq('id', dbId);
               return new Response(JSON.stringify({ ...job, status: "failed", error: pyData.error }), { headers: corsHeaders });
            }
            if (pyData.status === 'processing' || pyData.status === 'queued') {
               return new Response(JSON.stringify({ id: dbId, status: pyData.status, progress: pyData.progress }), { headers: corsHeaders });
            }
          }
        } catch (e) { console.error("Sync Error", e); }
      }
      return new Response(JSON.stringify(job), { headers: corsHeaders });
    }
    return new Response(JSON.stringify({error: "Not Found"}), { status: 404, headers: corsHeaders });
  } catch (e: any) {
    return new Response(JSON.stringify({ error: e.message }), { status: 500, headers: corsHeaders });
  }
});
