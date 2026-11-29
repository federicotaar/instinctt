package main

import "go.mau.fi/whatsmeow/types"

// route e' la decisione sul messaggio in ingresso: scartarlo o consegnarlo
// al backend, e con quale identita' del mittente e verso quale chat
// rispondere.
type route struct {
	ok      bool
	self    bool   // self-chat: il proprietario scrive a se stesso
	from    string // numero (solo cifre) del mittente; self-chat = account collegato
	replyTo string // JID della chat da cui e' arrivato, per rispondere li'
	reason  string // se scartato: group | dms_off | from_me
}

// routeInbound decide l'instradamento. WhatsApp indirizza ormai molte chat
// con i LID ("123@lid") invece del numero ("39...@s.whatsapp.net"): sia la
// self-chat sia i DM possono quindi arrivare con Chat/Sender in forma LID.
// Il confronto e' sull'utente (senza dispositivo) rispetto sia al numero sia
// al LID dell'account collegato, e il mittente LID viene tradotto in numero
// (SenderAlt o archivio LID), cosi' l'allowlist per numero continua a valere.
func routeInbound(src types.MessageSource, ownPN, ownLID types.JID, allowDMs bool,
	toPN func(types.JID) types.JID) route {
	isOwn := func(j types.JID) bool {
		return j.User != "" && (j.User == ownPN.User || (ownLID.User != "" && j.User == ownLID.User))
	}
	userChat := src.Chat.Server == types.DefaultUserServer || src.Chat.Server == types.HiddenUserServer
	if src.IsGroup || !userChat {
		return route{reason: "group"} // gruppi, canali, broadcast: mai
	}
	if isOwn(src.Chat) && (isOwn(src.Sender) || src.IsFromMe) {
		return route{ok: true, self: true, from: ownPN.User}
	}
	if !allowDMs {
		return route{reason: "dms_off"}
	}
	if src.IsFromMe {
		return route{reason: "from_me"} // l'account del ponte che scrive dal telefono non e' input
	}
	peer := src.Sender
	if peer.Server == types.HiddenUserServer {
		if alt := src.SenderAlt; alt.User != "" && alt.Server == types.DefaultUserServer {
			peer = alt
		} else if toPN != nil {
			if pn := toPN(peer); pn.User != "" && pn.Server == types.DefaultUserServer {
				peer = pn
			}
		}
	}
	return route{ok: true, from: peer.User, replyTo: src.Chat.ToNonAD().String()}
}
