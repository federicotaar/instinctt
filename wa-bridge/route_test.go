package main

import (
	"testing"

	"go.mau.fi/whatsmeow/types"
)

var (
	ownPN  = types.NewJID("393331112222", types.DefaultUserServer)
	ownLID = types.NewJID("99887766", types.HiddenUserServer)
)

func TestSelfChatPhoneForm(t *testing.T) {
	src := types.MessageSource{Chat: ownPN, Sender: ownPN, IsFromMe: true}
	r := routeInbound(src, ownPN, ownLID, false, nil)
	if !r.ok || !r.self || r.from != ownPN.User {
		t.Fatalf("self-chat in forma numero scartata: %+v", r)
	}
}

func TestSelfChatLIDForm(t *testing.T) {
	src := types.MessageSource{Chat: ownLID, Sender: ownLID, IsFromMe: true}
	r := routeInbound(src, ownPN, ownLID, false, nil)
	if !r.ok || !r.self || r.from != ownPN.User {
		t.Fatalf("self-chat in forma LID scartata: %+v", r)
	}
}

func TestSelfChatWithDeviceSuffix(t *testing.T) {
	dev := types.JID{User: ownPN.User, Device: 12, Server: types.DefaultUserServer}
	src := types.MessageSource{Chat: ownPN, Sender: dev, IsFromMe: true}
	r := routeInbound(src, ownPN, ownLID, false, nil)
	if !r.ok || !r.self {
		t.Fatalf("self-chat dal telefono (JID con dispositivo) scartata: %+v", r)
	}
}

func TestStrangerLIDDMNeedsAllowDMs(t *testing.T) {
	peer := types.NewJID("55501234", types.HiddenUserServer)
	src := types.MessageSource{Chat: peer, Sender: peer}
	if r := routeInbound(src, ownPN, ownLID, false, nil); r.ok || r.reason != "dms_off" {
		t.Fatalf("senza -allow-dms il DM non va consegnato: %+v", r)
	}
}

func TestStrangerLIDDMResolvedViaSenderAlt(t *testing.T) {
	peer := types.NewJID("55501234", types.HiddenUserServer)
	pn := types.NewJID("393473334444", types.DefaultUserServer)
	src := types.MessageSource{Chat: peer, Sender: peer, SenderAlt: pn}
	r := routeInbound(src, ownPN, ownLID, true, nil)
	if !r.ok || r.self || r.from != pn.User || r.replyTo != peer.String() {
		t.Fatalf("DM LID non instradato col numero: %+v", r)
	}
}

func TestStrangerLIDDMResolvedViaStore(t *testing.T) {
	peer := types.NewJID("55501234", types.HiddenUserServer)
	pn := types.NewJID("393473334444", types.DefaultUserServer)
	src := types.MessageSource{Chat: peer, Sender: peer}
	r := routeInbound(src, ownPN, ownLID, true, func(types.JID) types.JID { return pn })
	if !r.ok || r.from != pn.User {
		t.Fatalf("DM LID non risolto dall'archivio: %+v", r)
	}
}

func TestStrangerLIDDMUnresolvedStillDelivered(t *testing.T) {
	peer := types.NewJID("55501234", types.HiddenUserServer)
	src := types.MessageSource{Chat: peer, Sender: peer}
	r := routeInbound(src, ownPN, ownLID, true, func(types.JID) types.JID { return types.EmptyJID })
	if !r.ok || r.from != peer.User || r.replyTo != peer.String() {
		t.Fatalf("DM LID senza numero deve comunque creare la richiesta: %+v", r)
	}
}

func TestStrangerPhoneDM(t *testing.T) {
	peer := types.NewJID("393473334444", types.DefaultUserServer)
	src := types.MessageSource{Chat: peer, Sender: peer}
	r := routeInbound(src, ownPN, ownLID, true, nil)
	if !r.ok || r.from != peer.User || r.replyTo != peer.String() {
		t.Fatalf("DM numero non consegnato: %+v", r)
	}
}

func TestGroupsAndOwnPhoneDMsNeverDelivered(t *testing.T) {
	grp := types.NewJID("12345-678", types.GroupServer)
	peer := types.NewJID("393473334444", types.DefaultUserServer)
	if r := routeInbound(types.MessageSource{Chat: grp, Sender: peer, IsGroup: true}, ownPN, ownLID, true, nil); r.ok {
		t.Fatalf("i gruppi non vanno mai consegnati: %+v", r)
	}
	// Il proprietario che scrive dal telefono a un'altra persona non e' input.
	src := types.MessageSource{Chat: peer, Sender: ownPN, IsFromMe: true}
	if r := routeInbound(src, ownPN, ownLID, true, nil); r.ok {
		t.Fatalf("messaggio del proprietario verso altri consegnato: %+v", r)
	}
}
