import { useEffect, useRef, useState } from "react";
import type { Focus } from "@/lib/evidence";

// Run the presentation renderer in an opaque origin with no access to chat,
// cookies, storage or external resources. Only the two nonce scripts can run.
function shell(library: string) {
  const nonce = crypto.randomUUID().replaceAll("-", "");
  return `<!doctype html><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'nonce-${nonce}'; img-src data: blob:; font-src data:; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<style>body{margin:0;overscroll-behavior:contain}#slide{width:1100px;margin:auto}.pptx-preview-wrapper{background:transparent!important}a{pointer-events:none}</style>
<div id="slide"></div>
<script nonce="${nonce}" >${library.replace(/<\/script/gi, "<\\/script")}</script>
<script nonce="${nonce}">
const stage=document.getElementById('slide');
let deck, loading, page=0, zoom=100;
function resize(){stage.style.zoom=String(document.documentElement.clientWidth/1100*zoom/100)}
addEventListener("resize",resize);
addEventListener("message", async ({source,data})=>{
 if(source!==parent || data.type!=="show")return;
 zoom=data.zoom;resize();
 try{
 if(!deck) {
 deck=pptxPreview.init(stage,{width:1100,mode:"list"});
 loading=deck.load(data.file);
 }
 await loading;
 if(page!==data.page){
 deck.renderSingleSlide(data.page-1);
 page=data.page;
 scrollTo(0,0);
 }
 for(const a of stage.querySelectorAll('a'))a.removeAttribute('href');
 for(const el of stage.querySelectorAll('[data-citation]')){el.style.outline="";el.removeAttribute("data-citation")}
 const labels=[...stage.querySelectorAll('td,span,p')];
 for(const quote of data.quotes){
 const hits=labels.filter(el=>el.textContent.trim()===quote.trim());
 if(hits.length===1){hits[0].style.outline="3px solid orange";hits[0].dataset.citation="1";}
 }
 parent.postMessage("rendered","*");
 }catch{parent.postMessage("failed","*")}
});
</script>`;
}

export function SlidePreview({
  file,
  page,
  zoom,
  focus,
}: {
  file: ArrayBuffer;
  page: number;
  zoom: number;
  focus?: Focus;
}) {
  const frame = useRef<HTMLIFrameElement>(null);
  const [content, setContent] = useState("");
  const sent = useRef(false);
  const [ready, setReady] = useState(false);
  const [status, setStatus] = useState("loading");
  useEffect(() => {
    const controller = new AbortController();
    fetch("/slide-renderer.js", {
      signal: controller.signal,
      redirect: "error",
    })
      .then((response) => {
        if (!response.ok) throw Error();
        return response.text();
      })
      .then((source) => {
        if (!controller.signal.aborted) setContent(shell(source));
      })
      .catch(() => {
        if (!controller.signal.aborted) setStatus("failed");
      });
    const receive = (event: MessageEvent) => {
      if (
        event.source === frame.current?.contentWindow &&
        ["failed", "rendered"].includes(event.data)
      )
        setStatus(event.data);
    };
    window.addEventListener("message", receive);
    return () => {
      controller.abort();
      window.removeEventListener("message", receive);
    };
  }, []);
  useEffect(() => {
    if (ready) {
      frame.current?.contentWindow?.postMessage(
        {
          type: "show",
          file: sent.current ? undefined : file,
          page,
          zoom,
          quotes: focus?.quotes ?? [],
        },
        "*",
      );
      sent.current = true;
    }
  }, [ready, file, page, zoom, focus]);
  return (
    <>
      {status === "loading" && <div className="note">Opening slides…</div>}
      {status === "failed" && (
        <div className="error">
          Unable to render this slide. Try text view or download the original.
        </div>
      )}
      {content && (
        <iframe
          ref={frame}
          title="PowerPoint slide"
          sandbox="allow-scripts"
          srcDoc={content}
          onLoad={() => setReady(true)}
          style={{
            border: 0,
            visibility: status === "rendered" ? "visible" : "hidden",
          }}
        />
      )}
    </>
  );
}
