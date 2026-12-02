(() => {
  "use strict";
  const app=document.getElementById("connect-login-app");if(!app)return;
  const status=document.getElementById("connect-login-status");
  const form=document.getElementById("connect-login-form"),sw=document.getElementById("connect-switch");
  const routes=new Set(["/connect","/connect-quickbooks","/connect-desktop","/connect-online",
    "/connect-masters","/connect-master-sync","/connect-document-review","/connect-accounting-approvals",
    "/connect-sharefile","/connect-customers","/connect-client","/connect-communications"]);
  const route=app.dataset.next;
  if(!routes.has(route)||!app.dataset.csrf||/[{}]/.test(app.dataset.csrf)){
    status.textContent="Page session context was not loaded. Reload or use standard site login.";
    return;
  }
  const returnTo="/connect-login?next="+encodeURIComponent(route);
  async function post(method,data){
    const headers={"Accept":"application/json","Content-Type":"application/x-www-form-urlencoded;charset=UTF-8"};
    if(app.dataset.csrf)headers["X-Frappe-CSRF-Token"]=app.dataset.csrf;
    const response=await fetch("/api/method/"+method,{method:"POST",credentials:"same-origin",cache:"no-store",headers,body:new URLSearchParams(data)});
    const result=await response.json();
    if(!response.ok)throw Error(response.status===401||response.status===403?"Sign-in or session authorization failed. Check credentials or use standard site login.":"Request failed. Use standard site login if needed.");
    return result;
  }
  if(form){
    const button=document.getElementById("connect-login-submit"),password=document.getElementById("connect-password");
    button.disabled=false;
    form.addEventListener("submit",async event=>{
      event.preventDefault();if(button.disabled)return;
      button.disabled=true;status.textContent="Signing in…";
      try{
        const result=await post("login",{usr:document.getElementById("connect-user").value.trim(),pwd:password.value});
        if(result.message==="Logged In"||result.message==="No App"){
          location.replace(returnTo);
        }else{
          status.textContent="Additional authentication or password reset may be required. Continue using standard site login.";
        }
      }catch(error){status.textContent=error.message||"Sign-in failed.";}
      finally{password.value="";button.disabled=false;}
    });
  }
  if(sw){
    sw.disabled=false;
    sw.addEventListener("click",async ()=>{
      if(sw.disabled)return;
      sw.disabled=true;status.textContent="Signing out…";
      try{await post("logout",{});location.replace(returnTo);}
      catch(error){status.textContent=error.message||"Sign-out failed. Use the site logout or a private browser window.";sw.disabled=false;}
    });
  }
})();
