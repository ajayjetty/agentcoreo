# What the README claims, and the proof

The first column is how the claim starts in the README. `tests/test_docs.py` fails when a claim has no row or a named test is gone.

| Claim | Proof |
|---|---|
| Read a file or list a folder | test_write_then_read_and_list, test_read_tool_runs_without_asking |
| Write a file in the workspace | test_write_waits_for_yes |
| Run a shell command in the workspace | test_shell_runs_in_workspace, test_card_says_what_the_command_may_change |
| Search the web | test_parse_search (a saved page; the live site is not tested) |
| Read a web page | test_link_the_model_made_up_asks, test_search_result_does_not_ask |
| Search or read documents | test_documents_search_and_read_whole, test_word_file |
| Remember or look up facts | test_memory_tools, test_remember_asks_once_outside_text_was_read |
| Forget a fact | test_forget_keeps_the_row, test_all_outward_tools_ask |
| Use a skill | test_skills |
| Save a skill | test_skills, test_all_outward_tools_ask |
| Open a page in headless Chrome | test_render_runs_scripts_through_the_proxy, test_all_outward_tools_ask |
| Send a message to your Slack | test_messages_reach_only_the_connected_place, test_one_yes_sends_one_message_once (a stand-in, not the real services) |
| Choose an option in a list | test_choosing_asks, test_choose_an_option |
| Open a page, click or type | test_card_shows_the_real_item_not_the_models_words, test_password_refused |
| Hand a piece of work to a helper | test_helper_changes_ask_too |
| The server only listens on 127.0.0.1 | test_guards, test_api_needs_the_key_from_the_start_link, test_other_local_site_refused |
| A link you did not type | test_link_the_model_made_up_asks, test_link_the_user_typed_does_not_ask_but_a_longer_one_does |
| Every tool run is logged | test_read_tool_runs_without_asking, test_write_waits_for_yes |
| Closing the window or pressing Stop | test_closing_the_window_while_waiting_counts_as_no, test_stop_while_waiting_counts_as_no |
| Keys are kept out of the database | test_settings_keep_key_out_of_database, test_commands_cannot_read_keys_from_the_environment |
| The workspace may not contain | test_workspace_holding_the_apps_own_data_refused |
| On macOS a command you approve | test_writes_outside_refused, test_offline_commands_reach_nothing |
