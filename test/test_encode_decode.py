import pytest
from cryptography.fernet import Fernet

from encryption.encoder import (
    InvalidMasterPassword,
    VaultDecryptionError,
    create_vault,
    derive_key,
    rekey_vault,
    unlock_vault,
    vault_encoder,
)


@pytest.mark.encode_decode
def test_vault_encrypts_and_decrypts():
    salt, encrypted_vault_key, vault_key = create_vault("master-password")
    encoder = vault_encoder(vault_key)

    encrypted_value = encoder.encode("Hello")

    assert encoder.decode(encrypted_value) == "Hello"
    assert encrypted_vault_key != vault_key
    assert len(salt) == 16


@pytest.mark.encode_decode
def test_master_password_unlocks_vault():
    salt, encrypted_vault_key, vault_key = create_vault("master-password")

    assert unlock_vault("master-password", salt, encrypted_vault_key) == vault_key


@pytest.mark.encode_decode
def test_wrong_master_password_cannot_unlock_vault():
    salt, encrypted_vault_key, _ = create_vault("master-password")

    with pytest.raises(InvalidMasterPassword):
        unlock_vault("wrong-password", salt, encrypted_vault_key)


@pytest.mark.encode_decode
def test_different_salts_derive_different_keys():
    assert derive_key("same-password", b"1" * 16) != derive_key(
        "same-password", b"2" * 16
    )


@pytest.mark.encode_decode
def test_corrupted_ciphertext_raises_vault_decryption_error():
    encoder = vault_encoder(Fernet.generate_key())

    with pytest.raises(VaultDecryptionError):
        encoder.decode(b"not-a-valid-fernet-token")


@pytest.mark.encode_decode
def test_wrong_vault_key_raises_vault_decryption_error():
    writer = vault_encoder(Fernet.generate_key())
    reader = vault_encoder(Fernet.generate_key())

    encrypted = writer.encode("secret")
    with pytest.raises(VaultDecryptionError):
        reader.decode(encrypted)


@pytest.mark.encode_decode
def test_lookup_digest_is_keyed_and_deterministic():
    key1 = Fernet.generate_key()
    key2 = Fernet.generate_key()
    encoder1 = vault_encoder(key1)
    encoder2 = vault_encoder(key2)

    assert encoder1.lookup_digest("Google") == encoder1.lookup_digest("Google")
    assert encoder1.lookup_digest("Google") != encoder1.lookup_digest("GitHub")
    assert encoder1.lookup_digest("Google") != encoder2.lookup_digest("Google")


@pytest.mark.encode_decode
def test_rekey_vault_preserves_vault_key_with_new_salt():
    old_salt, _, vault_key = create_vault("old-master")
    new_salt, new_encrypted_key = rekey_vault("new-master", vault_key)

    assert new_salt != old_salt
    assert unlock_vault("new-master", new_salt, new_encrypted_key) == vault_key
    with pytest.raises(InvalidMasterPassword):
        unlock_vault("old-master", new_salt, new_encrypted_key)
    with pytest.raises(ValueError):
        rekey_vault("", vault_key)
