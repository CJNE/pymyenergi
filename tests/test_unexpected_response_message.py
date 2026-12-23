from pymyenergi.exceptions import unexpected_response


def test_message_names_the_fields_but_not_their_values():
    """Account replies can hold private data, so values stay out of the message."""
    reply = {"content": {"address": "1 Secret Street"}, "invitationId": "abc123"}

    message = str(unexpected_response("/api/Location", reply))

    assert "/api/Location" in message
    assert "content" in message and "invitationId" in message
    assert "Secret" not in message and "abc123" not in message


def test_message_keeps_the_api_error_code():
    """status and statustext are the API's own error, needed for bug reports."""
    reply = {"status": "-14", "statustext": "Server busy"}

    message = str(unexpected_response("/cgi-jstatus-Z1", reply))

    assert "-14" in message and "Server busy" in message


def test_message_for_a_reply_that_is_not_an_object():
    message = str(unexpected_response("/api/Location", ["1 Secret Street"]))

    assert "list" in message and "Secret" not in message


def test_query_values_are_hidden():
    """The message names the path, not the serial or hub id in the query."""
    message = str(unexpected_response("/api/Hubs?hubId=123&invitationId", {}))

    assert "/api/Hubs?hubId=***&invitationId" in message
    assert "123" not in message


def test_equals_in_the_path_is_kept():
    """Only the query is masked, so the path and parameter names stay readable."""
    message = str(unexpected_response("/api/charge=now?serialNo=123", {}))

    assert "/api/charge=now?serialNo=***" in message
