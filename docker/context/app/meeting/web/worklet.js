class Capture extends AudioWorkletProcessor {
 constructor(){super();this.buf=new Float32Array(sampleRate);this.n=0;this.port.onmessage=e=>{if(e.data==='flush'){this.emit();this.port.postMessage({flushed:true});}};}
 emit(){if(!this.n)return;const count=Math.round(this.n*16000/sampleRate),out=new Int16Array(count);let power=0;
 for(let i=0;i<count;i++){const x=i*sampleRate/16000,j=Math.floor(x),f=x-j;const v=this.buf[Math.min(j,this.n-1)]*(1-f)+this.buf[Math.min(j+1,this.n-1)]*f;out[i]=Math.max(-32768,Math.min(32767,Math.round(v*32767)));power+=v*v;}
 this.port.postMessage({pcm:out.buffer,level:Math.sqrt(power/Math.max(1,count))},[out.buffer]);this.n=0;}
 process(inputs){const x=inputs[0]?.[0];if(x)for(let i=0;i<x.length;i++){this.buf[this.n++]=x[i];if(this.n===this.buf.length)this.emit();}return true;}
}
registerProcessor('meeting-capture',Capture);
