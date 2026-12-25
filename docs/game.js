import { Chess } from './vendor/chess.js'
import pieces from './pieces.js'

const $ = id => document.getElementById(id)
const token = () => crypto.randomUUID()
const room = location.hash.slice(1)
const key = 'chessbot:' + room
const host = !!room && sessionStorage.getItem(key + ':host') === 'yes'
const side = host ? 'w' : 'b'
const ticket = sessionStorage.getItem(key + ':ticket') || token()
let game = new Chess(), selected, local = false, connected = false
let peer, link, timeout, guest, resigned, request, round = 0
const flipped = !!room && !host
const name = color => color === 'w' ? 'Белые' : 'Чёрные'
const ended = () => resigned || game.isGameOver()
const myTurn = () => !ended() && (local || connected && game.turn() === side)
const state = () => ({ moves: game.history(), resigned, request, round })

function restore(data) {
  const next = new Chess()
  for (const move of data.moves) next.move(move)
  game = next
  ;({resigned, request, round} = data)
  selected = null
}

function render() {
  const board = $('board')
  const history = game.history({verbose:true})
  const last = history.at(-1)
  const legal = selected ? game.moves({square:selected,verbose:true}) : []
  board.replaceChildren()
  for (let i=0;i<64;i++) {
    const n = flipped ? 63-i : i
    const sq = 'abcdefgh'[n%8] + (8-Math.floor(n/8))
    const p = game.get(sq)
    const btn = document.createElement('button')
    btn.dataset.sq = sq
    btn.setAttribute('aria-label',sq)
    if ((n%8+Math.floor(n/8))%2) btn.classList.add('dark')
    if (last && [last.from,last.to].includes(sq)) btn.classList.add('last')
    if (sq === selected) btn.classList.add('selected')
    if (legal.some(m=>m.to===sq)) btn.classList.add('target',p?'capture':'quiet')
    if (p) {
      if (p.type==='k' && p.color===game.turn() && game.inCheck()) btn.classList.add('check')
      btn.innerHTML='<svg viewBox="0 0 100 100">'+pieces[p.color==='w'?p.type.toUpperCase():p.type]+'</svg>'
    }
    if (i%8===0) btn.innerHTML+='<small class="rank">'+sq[1]+'</small>'
    if (i>=56) btn.innerHTML+='<small class="file">'+sq[0]+'</small>'
    btn.onclick=()=>choose(sq)
    board.append(btn)
  }
  for (const id of ['top','bottom']) {
    const color = (id==='bottom')!==flipped?'w':'b'
    $(id).classList.toggle('black',color==='b')
    $(id).innerHTML='<span>'+name(color)+(room && color===side?' · Вы':'')+'</span>'+
      (!ended() && color===game.turn()?'<em>ХОД</em>':'')
  }
  $('moves').replaceChildren()
  history.forEach((move,i)=>{
    if (i%2===0) {
      const row=document.createElement('div')
      row.innerHTML='<span>'+(i/2+1)+'.</span>'
      $('moves').append(row)
    }
    const cell=document.createElement('span')
    cell.textContent=move.san
    $('moves').lastChild.append(cell)
  })
  if (!history.length) $('moves').textContent='Ходов пока нет'
  $('moves').scrollTop=$('moves').scrollHeight
  $('actions').hidden=!(connected || local)
  $('resign').hidden=!!ended()
  $('again').hidden=!ended()
  $('again').disabled=request===side
  $('again').textContent=request===side?'Ждём ответа…':request?'Принять реванш':'Реванш'
  if (local || connected) {
    $('state').textContent=resigned?name(resigned)+' сдались':game.isCheckmate()? 'Мат · '+name(game.turn()==='w'?'b':'w')+' победили':
      game.isDraw()?'Ничья':(game.inCheck()?'Шах · ':'')+(local?'Ходят '+name(game.turn()).toLowerCase():myTurn()?'Ваш ход':'Ход друга')
  }
}

function choose(square) {
  if (!myTurn()) return
  const move=selected && game.moves({square:selected,verbose:true}).find(m=>m.to===square)
  if (!move) {
    selected=game.get(square)?.color===game.turn() && selected!==square?square:null
    return render()
  }
  const send=promotion=>act({type:'move',from:move.from,to:square,promotion})
  if (!move.promotion) return send()
  const dialog=$('promotion')
  dialog.querySelector('div').replaceChildren()
  for (const [piece,label] of Object.entries({q:'Ферзь',r:'Ладья',b:'Слон',n:'Конь'})) {
    const button=document.createElement('button')
    button.textContent=label
    button.onclick=()=>{dialog.close();send(piece)}
    dialog.querySelector('div').append(button)
  }
  dialog.showModal()
}

// Only the host commits moves. Both boards replay legal moves from the start.
function publish() {
  selected=null
  if (host) {
    sessionStorage.setItem(key,JSON.stringify({...state(),guest}))
    if (link?.open) link.send(state())
  }
  render()
}
function apply(msg,color) {
  if (!msg || msg.round!==round || msg.ply!==game.history().length) return publish()
  if (msg.type==='again' && ended()) {
    if (local || request && request!==color) {
      game.reset();round++;request=null;resigned=null
    } else request=color
  } else if (!ended() && msg.type==='resign') resigned=color
  else if (!ended() && msg.type==='move' && game.turn()===color) {
    try {game.move({from:msg.from,to:msg.to,promotion:msg.promotion})} catch {}
  }
  publish()
}
function act(msg) {
  if (!local && !connected) return
  Object.assign(msg,{round,ply:game.history().length})
  if (host || local) apply(msg,local?game.turn():side)
  else if (link?.open) link.send(msg)
}
function offline(message) {
  clearTimeout(timeout)
  connected=false
  selected=null
  $('promotion').close()
  $('state').textContent=message
  $('retry').hidden=false
  render()
}
function attach(conn) {
  conn.on('open',()=>{
    if (host && (link?.open || guest && conn.metadata?.ticket!==guest || !conn.metadata?.ticket)) {
      conn.send({busy:true})
      return
    }
    link=conn
    if (host) {
      guest=conn.metadata.ticket
      connected=true
      $('invite').hidden=true
      $('retry').hidden=true
      publish()
    }
  })
  conn.on('data',msg=>{
    if (conn!==link) return
    if (host) return apply(msg,'b')
    if (msg.busy) return offline('В комнате уже два игрока')
    try { restore(msg) } catch {return offline('Ошибка синхронизации')}
    clearTimeout(timeout)
    connected=true
    $('retry').hidden=true
    render()
  })
  const lost=()=>{
    if (conn!==link) return
    link=null
    offline(host?'Друг отключился. Ждём возвращения…':'Связь прервалась')
  }
  conn.on('close',lost)
  conn.on('error',lost)
}
function start() {
  $('home').hidden=true
  $('state').textContent='Подключение…'
  sessionStorage.setItem(key+':ticket',ticket)
  if (host && sessionStorage.getItem(key)) {
    const saved=JSON.parse(sessionStorage.getItem(key))
    guest=saved.guest
    restore(saved)
  }
  timeout=setTimeout(()=>offline('Нет соединения. Проверьте сеть.'),20000)
  peer=new Peer(host?'chessbot-'+room:undefined,{secure:true})
  peer.on('open',()=>{
    if (host) {
      clearTimeout(timeout)
      $('invite').hidden=false
      $('url').value=location.href
      $('state').textContent='Ждём друга'
    } else attach(peer.connect('chessbot-'+room,{reliable:true,metadata:{ticket}}))
  })
  peer.on('connection',conn=>host?attach(conn):conn.close())
  peer.on('error',()=>{if (!connected) offline('Комната недоступна. Проверьте ссылку и сеть.')})
}
$('create').onclick=()=>{
  const id=token()
  sessionStorage.setItem('chessbot:'+id+':host','yes')
  location.hash=id
}
window.onhashchange=()=>location.reload()
$('new').onclick=()=>{
  if (!connected || ended() || confirm('Покинуть текущую партию?')) location.href=location.pathname
}
$('local').onclick=()=>{local=true;$('home').hidden=true;render()}
$('retry').onclick=()=>location.reload()
$('copy').onclick=async()=>{
  try {await navigator.clipboard.writeText(location.href);$('copy').textContent='Ссылка скопирована'}
  catch {$('url').select();$('copy').textContent='Скопируйте выделенную ссылку'}
}
$('resign').onclick=()=>{if (confirm('Сдаться?')) act({type:'resign'})}
$('again').onclick=()=>act({type:'again'})
if (/^[0-9a-f-]{36}$/.test(room)) start()
render()
