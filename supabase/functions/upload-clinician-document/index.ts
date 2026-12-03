import { createClient } from "https://esm.sh/@supabase/supabase-js@2";

const corsHeaders = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Methods": "POST, OPTIONS, GET",
  "Access-Control-Allow-Headers": "authorization, x-client-info, apikey, content-type",
  "Access-Control-Max-Age": "86400",
};

function json(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { ...corsHeaders, "Content-Type": "application/json" },
  });
}

Deno.serve(async (req: Request) => {
  // A 204 response MUST have a null body. Returning "ok" with 204 throws
  // before CORS preflight can complete, causing browser fetch() to fail.
  if (req.method === "OPTIONS") {
    return new Response(null, { status: 204, headers: corsHeaders });
  }
  if (req.method === "GET") {
    return json({ service: "upload-clinician-document", status: "ready" });
  }
  if (req.method !== "POST") return json({ error: "Method not allowed" }, 405);

  try {
    const form = await req.formData();
    const accessToken = String(form.get("access_token") || "");
    const requestId = String(form.get("request_id") || "");
    const documentType = String(form.get("document_type") || "");
    const file = form.get("file");

    if (!accessToken || !requestId || !(file instanceof File)) {
      return json({ error: "Missing authentication, request, or file data." }, 400);
    }
    if (!["identity", "professional_license", "qualification_certificate", "other"].includes(documentType)) {
      return json({ error: "Invalid document type." }, 400);
    }
    if (file.size <= 0 || file.size > 10 * 1024 * 1024) {
      return json({ error: "Each document must be no larger than 10 MB." }, 400);
    }
    const mime = file.type.toLowerCase();
    if (!["application/pdf", "image/jpeg", "image/png"].includes(mime)) {
      return json({ error: "Only PDF, JPG, and PNG files are accepted." }, 400);
    }

    const supabaseUrl = Deno.env.get("SUPABASE_URL");
    const anonKey = Deno.env.get("SUPABASE_ANON_KEY");
    if (!supabaseUrl || !anonKey) return json({ error: "Upload service is not configured." }, 500);

    const supabase = createClient(supabaseUrl, anonKey, {
      auth: { persistSession: false, autoRefreshToken: false },
      global: { headers: { Authorization: "Bearer " + accessToken } },
    });

    const { data: authData, error: authError } = await supabase.auth.getUser(accessToken);
    if (authError || !authData.user) return json({ error: "Your session is invalid or expired. Please sign in again." }, 401);

    const { data: request, error: requestError } = await supabase
      .from("clinician_account_requests")
      .select("id, user_id, status")
      .eq("id", requestId)
      .eq("user_id", authData.user.id)
      .maybeSingle();

    if (requestError) return json({ error: "Could not verify your application: " + requestError.message }, 400);
    if (!request || request.status !== "draft") return json({ error: "This application is not an editable draft." }, 403);

    const extension = file.name.includes(".") ? file.name.split(".").pop()!.toLowerCase() : "";
    if (!["pdf", "jpg", "jpeg", "png"].includes(extension)) return json({ error: "Unsupported file extension." }, 400);

    const safeName = documentType + "-" + file.size + "-" + (file.lastModified || 0) + "." + extension;
    const storagePath = authData.user.id + "/" + requestId + "/" + safeName;

    const { data: uploaded, error: uploadError } = await supabase.storage
      .from("clinician-applications")
      .upload(storagePath, file, {
        cacheControl: "3600",
        upsert: true,
        contentType: mime,
      });

    if (uploadError) return json({ error: "Storage upload failed: " + uploadError.message }, 400);

    return json({
      success: true,
      path: uploaded.path,
      original_name: file.name.slice(0, 255),
      mime_type: mime,
      size_bytes: file.size,
    });
  } catch (error) {
    const message = error instanceof Error ? error.message : String(error);
    return json({ error: "Upload request failed: " + message }, 500);
  }
});
